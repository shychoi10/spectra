#!/usr/bin/env python3
"""Meeting 생성기와 TDoc 생성기의 회의 식별자 추출 결과를 비교합니다.

Phase-1의 02_reference_classes.py는 Meeting 노드를 생성하고,
03_tdoc_instances.py는 TDoc의 presentedAt 대상을 지정합니다. 적재기는 기존
Meeting ID를 MATCH해 연결하므로 두 생성기의 결과가 다르면 연결이 누락됩니다.

검사 항목:
  A. 각 WG의 phase-1/jsonld/meeting_id.py와 두 사용 모듈을 불러올 수 있는지.
  B. 보관한 TDoc List 파일명과 합성 경계 사례에서 두 추출 결과가 같은지.
  C. 지원하는 형식에서 _EOM·_EOPM과 실제 전자회의 표시 -e를 구분하는지.
  D. KG에 회의와 연결되지 않은 TDoc이 있는지. --no-kg로 명시적으로 생략합니다.

WG별로 지원하는 파일명 형식의 차이를 유지합니다. 경계 검사는 추출기가 해석할 수
있는 형식에 적용하며, 실제 입력을 두 추출기 모두 해석하지 못하면 실패합니다.
규칙은 docs/tsg/build/standards/meeting_id_normalization.md §3을 따릅니다.

사용:
    python3 check_meeting_extractor_parity.py [--wg RAN3] [--no-kg]"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

# 공통 credentials 모듈로 자격증명을 읽습니다. 별도의 평문 기본값은 두지 않습니다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402

#: 검사할 TSG를 선언하고 WG·경로·포트를 레지스트리에서 조회합니다.
COVERED_TSGS = ("RAN",)
WGS = list(axis.wgs_in(COVERED_TSGS))
#: WG별 Bolt 포트는 레지스트리에서 조회합니다.
BOLT_PORTS = axis.bolt_ports(COVERED_TSGS)

# E_BOUNDARY는 지원하는 형식의 전자회의 표시 유무를 검사합니다.
# AGREEMENT_ONLY는 WG별 지원 범위가 다른 형식에서 두 사용 코드의 결과만 비교합니다.
# {W}는 WG 이름, {P}는 레지스트리에 등록된 해당 WG의 공식 회의 폴더 접두사입니다.
E_BOUNDARY = [
    ("TDoc_List_Meeting_{W}#127_EOM_v5.xlsx", False),
    ("TDoc_List_Meeting_{W}#127_EOMv5.xlsx", False),
    ("TDoc_List_Meeting_{W}#116_EOPM.xlsx", False),
    ("TDoc_List_Meeting_{W}#116_Electronic_notes.xlsx", False),
    ("TDoc_List_Meeting_{W}#127-e.xlsx", True),
    ("TDoc_List_Meeting_{W}#127_e.xlsx", True),
    ("TDoc_List_Meeting_{W}#127-e 7.1.xlsx", True),
    ("TDoc_List_{P}127.xlsx", False),
    ("TDoc_List_{P}127_e.xlsx", True),
    ("TDoc_List_Meeting_{W}-127_29-03-2019.xlsx", False),
]

AGREEMENT_ONLY = [
    "TDoc_List_Meeting_{W}#127-bis.xlsx",
    "TDoc_List_Meeting_{W}#127-bis-e.xlsx",
    "TDoc_List_Meeting_{W}#127bis_EOM_v04.xlsx",
    "TDoc_List_Meeting_{W}#127-Bis_final.xlsm",
    "TDoc_List_{P}127bis.xlsx",
    "TDoc_List_Meeting_{W}-127Bis_10-05-2019.xlsx",
]

FIXTURES = [t for t, _ in E_BOUNDARY] + AGREEMENT_ONLY


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def consumers(wg: str):
    """선택 WG의 두 생성기를 불러옵니다.

    이름이 같은 WG별 형제 모듈을 sys.modules에서 제거한 뒤 불러와, 앞서 읽은 WG의
    meeting_id·tdoc_list_binding 등이 다른 WG의 구현으로 재사용되는 것을 방지합니다.
    """
    base = (axis.tree_path("scripts", wg=wg) / "phase-1" / "jsonld").resolve()
    sys.path.insert(0, str(base))
    for sibling in base.glob("*.py"):
        sys.modules.pop(sibling.stem, None)
    try:
        m02 = load(base / "02_reference_classes.py", f"{wg}__02")
        m03 = load(base / "03_tdoc_instances.py", f"{wg}__03")
    finally:
        sys.path.remove(str(base))
    return base, m02, m03


def id_of(value) -> str | None:
    """`02` 는 (식별자, WG) 를, `03` 은 식별자를 돌려준다."""
    if isinstance(value, tuple):
        if len(value) != 2:
            raise ValueError("Meeting extractor tuple must contain identity and WG")
        value = value[0]
    if value is not None and (not isinstance(value, str) or not value.strip()):
        raise ValueError("Meeting extractor identity must be nonempty text or None")
    return value


def kg_unlinked(wg: str) -> tuple[int, str]:
    """tdocNumber가 있는 TDoc 중 Meeting에 연결되지 않은 노드 수와 예시를 반환합니다."""
    from neo4j import GraphDatabase, READ_ACCESS
    pw = credentials.neo4j_password()
    driver = GraphDatabase.driver(f"bolt://localhost:{BOLT_PORTS[wg]}", auth=("neo4j", pw))
    try:
        with driver.session(default_access_mode=READ_ACCESS) as s:
            n = s.run("MATCH (t:Tdoc) WHERE t.tdocNumber IS NOT NULL "
                      "AND NOT (t)-[:PRESENTED_AT]->(:Meeting) RETURN count(t) AS c").single()["c"]
            if type(n) is not int or n < 0:
                raise ValueError("Unlinked Tdoc count must be a nonnegative integer")
            ex = s.run("MATCH (t:Tdoc) WHERE t.tdocNumber IS NOT NULL "
                       "AND NOT (t)-[:PRESENTED_AT]->(:Meeting) "
                       "RETURN t.tdocNumber AS n LIMIT 3").value()
        return n, ", ".join(ex)
    finally:
        driver.close()


def check_wg(wg: str, use_kg: bool) -> dict:
    base = (axis.tree_path("scripts", wg=wg) / "phase-1" / "jsonld").resolve()
    shared = base / "meeting_id.py"
    try:
        base, m02, m03 = consumers(wg)
    except Exception as exc:
        # 사용 모듈을 불러오지 못한 경우도 검사 실패로 기록합니다.
        return {"wg": wg, "files": 0, "missing_shared": True,
                "load_error": f"{type(exc).__name__}: {exc}",
                "disagree": [], "fixture_disagree": [], "boundary": [],
                "kg_unlinked": 0, "kg_unlinked_examples": "", "kg_error": None,
                "blocking": 1}

    tdoc_list = axis.tree_path("ontology_input", wg=wg, doc_type="meetings") / "TDoc_List"
    if not tdoc_list.is_dir():
        raise ValueError(f"TDoc List input directory is missing: {tdoc_list}")
    names = sorted(p.name for p in tdoc_list.iterdir() if p.is_file())
    if not names:
        raise ValueError(f"TDoc List input observation is empty: {tdoc_list}")

    disagree = []
    for fn in names:
        a = id_of(m02.extract_meeting_from_filename(fn))
        b = id_of(m03.extract_meeting_from_filename(fn))
        if a is None and b is None:
            raise ValueError(f"Both meeting extractors cannot interpret input: {fn}")
        if a != b:
            disagree.append(f"{fn}: 02→{a!r} ↔ 03→{b!r}")

    fixture_disagree, boundary = [], []
    prefix = axis.meeting_folder_prefixes(wg)[0]
    fixture_answers = {}
    for tmpl in FIXTURES:
        fn = tmpl.format(W=wg, P=prefix)
        a = id_of(m02.extract_meeting_from_filename(fn))
        b = id_of(m03.extract_meeting_from_filename(fn))
        fixture_answers[fn] = (a, b)
        if a != b:
            fixture_disagree.append(f"{fn}: 02→{a!r} ↔ 03→{b!r}")
    for tmpl, wants_e in E_BOUNDARY:
        fn = tmpl.format(W=wg, P=prefix)
        a, _ = fixture_answers[fn]
        if a is None:          # 이 WG 가 읽지 않는 형식 — 지원 범위 차이는 결함이 아니다
            continue
        if a.endswith("-e") is not wants_e:
            boundary.append(f"{fn} → {a!r} (개최 형식 표시가 {'있어야' if wants_e else '없어야'} 한다)")
    if not any(a is not None and b is not None for a, b in fixture_answers.values()):
        raise ValueError("Meeting extractors support no comparison fixture")

    unlinked, unlinked_ex = (0, "")
    kg_error = None
    if use_kg:
        try:
            unlinked, unlinked_ex = kg_unlinked(wg)
        except Exception as exc:
            kg_error = f"{type(exc).__name__}: {exc}"

    return {
        "wg": wg, "files": len(names),
        "missing_shared": not shared.exists(), "load_error": None,
        "disagree": disagree, "fixture_disagree": fixture_disagree,
        "boundary": boundary,
        "kg_unlinked": unlinked, "kg_unlinked_examples": unlinked_ex, "kg_error": kg_error,
        "blocking": (0 if shared.exists() else 1) + len(disagree) + len(fixture_disagree)
                    + len(boundary) + unlinked + (1 if kg_error else 0),
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wg", choices=WGS + ["ALL"], default="ALL")
    ap.add_argument("--no-kg", action="store_true", help="Neo4j 결과 확인(D)을 건너뛴다")
    args = ap.parse_args(argv[1:])

    targets = WGS if args.wg == "ALL" else [args.wg]
    total = 0
    for wg in targets:
        try:
            r = check_wg(wg, use_kg=not args.no_kg)
        except Exception as exc:
            print(f"🔴 [{wg}] 관측 실패: {type(exc).__name__}: {exc}")
            total += 1
            continue
        total += r["blocking"]
        mark = "🔴" if r["blocking"] else "✅"
        print(f"\n{mark} [{wg}] TDoc List {r['files']}개 · 적대 표본 {len(FIXTURES)}개(경계 주장 {len(E_BOUNDARY)})")
        if r["missing_shared"]:
            print("  🔴 phase-1/jsonld/meeting_id.py 를 부를 수 없다 — 규칙 자리가 사라졌거나 "
                  "다시 두 벌로 갈라졌다")
            if r.get("load_error"):
                print(f"     {r['load_error']}")
        for d in r["disagree"]:
            print(f"  🔴 실입력에서 두 소비자의 답이 다르다: {d}")
        for d in r["fixture_disagree"]:
            print(f"  🔴 적대 표본에서 두 소비자의 답이 다르다: {d}")
        for b in r["boundary"]:
            print(f"  🔴 단어 경계: {b}")
        if r["kg_error"]:
            print(f"  🔴 KG 확인 실패 — {r['kg_error']}")
        elif r["kg_unlinked"]:
            print(f"  🔴 회의에 매달리지 못한 Tdoc {r['kg_unlinked']}건 ({r['kg_unlinked_examples']})")
        if not r["blocking"]:
            print("  ✅ 공유 규칙 모듈이 존재하고 두 소비자의 검사 입력·표본 답이 같다")

    if total:
        print(f"\n🔴 어긋남 {total}건 — 이 상태로 재적재하면 Tdoc 이 회의에 매달리지 못한다")
        return 1
    scope = "파일명·표본 (--no-kg)" if args.no_kg else "파일명·표본·KG"
    print(f"\n✅ 선택한 {len(targets)} WG 두 소비자 합치 · 검사 범위: {scope}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
