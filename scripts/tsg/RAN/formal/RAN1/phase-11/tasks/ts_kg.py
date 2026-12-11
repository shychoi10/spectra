#!/usr/bin/env python3
"""ts_kg.py — Phase-11 Task TS-1: TS 구조 KG 반영 (release-aware).

Spec: docs/tsg/RAN/formal/RAN1/phase-11/design-spec/TS_TR_CR_update.md §3 TS-1
Ontology: Section sectionId = {spec}-{Rel-NN}-{num}; Spec = 허브(specRelease 없음)
  + release-변형(specNumber+specRelease, IN_RELEASE_OF→허브) hybrid (TTL v4.1.0).
Cycle: release-aware corpus 전환 — phase-3 파서가 parse_spec_release(spec, release,
  rel_dir) API + ts_{spec}_{release}.json 출력으로 재설계되어 구 latest-only API
  (parse_single_ts / extract_all_references / extract_spec_version_from_filename)가
  소멸. TS-1을 release-aware로 재설계.
배경: TS-1의 고유 역할 =
  ① 신규 docx의 release 판정 (cover page = release 정본, ts_cover_metadata)
  ② TS/{WG}/source/{spec}/{release}/ 동기화 (canonical SoT 유지 — phase-3/7
     전체 재파싱·release 그룹핑이 모두 이 자리 기준)
  ③ 해당 (spec, release) 스코프 KG 삭제 (release-변형 Spec 기준; 타 release 보존)
  ④ phase-3 전체 재파싱 subprocess — 부분 파싱 금지 이유: 타 spec→갱신 spec의
     reference 해소가 구버전 섹션 우주 기준으로 남으면 JSON-LD가 소멸 섹션을
     참조(placeheld ghost 재생성 위험, phase-5 _dynamicCreated 선례)
  ⑤ 기존 JSON-LD 생성 + Neo4j 적재 subprocess 체인 재사용 (이미 release-aware)
  ⑥ 비-구조 외부 엣지(CR/TR/Feature/Entity→Section) capture→repoint —
     phase-4 JSON-LD가 legacy sectionId라 "후속 CR-1/TR-1 재실행 복구" 가정이
     release-aware 전환으로 무효. migrate_to_release_aware.py 선례 패턴을
     (spec, release) 스코프로 내장: 삭제 전 capture(+로그 영속화) → 재적재 후
     동일 sectionNumber로 repoint(renumber/삭제된 절만 drop + 로그).
     삭제 직전 capture 를 pending 파일로 남기고 repoint 가 끝나야 지운다 —
     삭제 뒤 실패한 실행의 엣지는 다음 실행이 pending 에서 읽어 함께 repoint 한다.
멱등 전략: "(spec, release) 스코프 삭제 후 전체 MERGE 재적재 + 외부 엣지 repoint".
  삭제는 스코프 사본을 뜨는 것과 한 트랜잭션에서 한다. 적재가 끝나기 전에 실패하면
  그 사본으로 스코프를 되돌려, 실패한 실행이 KG 를 비운 채 남기지 않는다.
사용: run_update.py 경유 (Task TS-1) 또는 run_ts_kg(config, state, targets, dry_run)
LLM 호출: 0건
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[7]

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-11"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common" / "phase-0"))

from core.config_ext import Phase11Config  # noqa: E402
from core.state_ext import Phase11StateManager, write_json_atomic  # noqa: E402
from ts_cover_metadata import _find_doc, cover_release, cover_version  # noqa: E402
from ts_release_slots import orphan_conversions  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
from ts_source_bindings import require_unbound_sections  # noqa: E402
from ts_structure_reconcile import validate_ts_inputs  # noqa: E402

logger = logging.getLogger(__name__)

TS_DIR = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "TS"

# DETACH DELETE로 죽지만 phase-3 로더가 재생성하지 않는 비-구조 Section 엣지.
# (name, direction). SRC_OUT = (src)-[r]->(sec), SRC_IN = (sec)-[r]->(src).
# 앞 여섯은 scripts/tsg/RAN/formal/{WG}/phase-3/neo4j/migrate_to_release_aware.py NONSTRUCT_EDGES 와 같다.
# ANCHORS 는 이메일 phase-3 생성 코드(scripts/tsg/RAN/email/{WG}/phase-3/neo4j/)가 거는
# EmailMessage→Section 엣지다. 이메일 파이프라인을 다시 돌리기 전에는 되살아나지 않으므로 함께 옮긴다.
NONSTRUCT_EDGES = [
    ("MODIFIES_SECTION", "SRC_OUT"),
    ("MODIFIED_BY_CR", "SRC_IN"),
    ("IMPACTS_SECTION", "SRC_OUT"),
    ("CANDIDATE_IMPACTS_SECTION", "SRC_OUT"),
    ("SECTION_IMPACTED_BY", "SRC_IN"),
    ("HAS_COMPONENT_SECTION", "SRC_OUT"),
    ("definedInSection", "SRC_OUT"),
    ("SOURCE_UNIT_IN_SECTION", "SRC_OUT"),
    ("sourceUnitInSection", "SRC_OUT"),
    ("assertionObject", "SRC_OUT"),
    ("assertionSubject", "SRC_OUT"),
    ("ANCHORS", "SRC_OUT"),
]

# 같은 (src, Section) 사이에 같은 타입 엣지가 여럿 서는 타입의 정체 키 = 생성 코드의 MERGE 키.
# 이메일 phase-3 생성 코드는 ANCHORS 를 (context_chunk_id, entity_URI) 로 MERGE 한다.
# 여기 없는 타입은 (src, Section) 쌍이 곧 엣지의 정체다.
EDGE_IDENTITY_KEYS = {"ANCHORS": ("context_chunk_id", "entity_URI")}


def edge_identity(e: dict) -> tuple:
    """capture 한 엣지 하나의 정체 — 관계·방향·src·절 번호 + 생성 코드 MERGE 키 값."""
    keys = EDGE_IDENTITY_KEYS.get(e["rel_type"], ())
    return (e["rel_type"], e["direction"], e["src_eid"], e["secnum"],
            tuple((e.get("props") or {}).get(k) for k in keys))


def capture_external_edges(session, spec_number: str, release: str) -> list[dict]:
    """(spec, release) Section의 비-구조 외부 엣지 capture (삭제 전).

    src 노드(Tdoc/CR/TRImpact/Feature/entity/EmailMessage)는 삭제되지 않으므로 elementId로
    추적, 재적재 후 동일 sectionNumber의 신규 Section으로 repoint한다.
    """
    captured = []
    for rel_type, direction in NONSTRUCT_EDGES:
        if direction == "SRC_OUT":
            pattern = f"(src)-[r:`{rel_type}`]->(sec:Section)"
        else:
            pattern = f"(sec:Section)-[r:`{rel_type}`]->(src)"
        rows = session.run(
            f"""
            MATCH {pattern}
            MATCH (sec)-[:BELONGS_TO_SPEC]->(sp:Spec {{specNumber: $spec, specRelease: $release}})
            RETURN elementId(src) AS src_eid, head(labels(src)) AS src_label,
                   sec.sectionNumber AS secnum, properties(r) AS props
            """,
            spec=spec_number, release=release,
        )
        for rec in rows:
            captured.append({
                "rel_type": rel_type,
                "direction": direction,
                "src_eid": rec["src_eid"],
                "src_label": rec["src_label"],
                "secnum": rec["secnum"],
                "props": rec["props"] or {},
            })
    return captured


def edge_capture_paths(config: Phase11Config, spec_number: str,
                       release: str) -> tuple[Path, Path]:
    """(capture 로그, 재시도 복원용 pending) 경로.

    로그는 실행마다 그 실행이 repoint 할 목록으로 덮어쓴다. pending 은 KG 삭제 직전에
    쓰고 repoint 가 끝난 뒤 지운다 — 남아 있다는 것은 삭제한 실행이 repoint 전에
    끊겼다는 뜻이다.
    """
    cap_dir = (PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / config.wg_name
               / "phase-11" / "ts1-edge-capture")
    return (cap_dir / f"{spec_number}_{release}.json",
            cap_dir / f"{spec_number}_{release}.pending.json")


def merge_pending_capture(captured: list[dict], pending_path: Path) -> tuple[list[dict], int]:
    """현재 capture 에 앞선 실행이 남긴 pending capture 를 합친다.

    삭제 뒤 실패한 실행이 지운 엣지는 지금 DB 에 없어서 현재 capture 로는 잡히지 않는다.
    같은 엣지(edge_identity)는 현재 DB 의 속성을 쓴다. pending 을 읽지 못하면
    복원 근거를 잃은 채 다시 지우게 되므로 예외를 그대로 올린다.
    반환: (합친 목록, pending 에서만 온 엣지 수)
    """
    if not pending_path.exists():
        return captured, 0
    with open(pending_path, encoding="utf-8") as f:
        pending = json.load(f)
    if not isinstance(pending, list):
        raise ValueError(f"pending capture 형식 오류(list 아님): {pending_path}")

    seen = {edge_identity(e) for e in captured}
    merged = list(captured)
    restored = 0
    for e in pending:
        if edge_identity(e) in seen:
            continue
        seen.add(edge_identity(e))
        merged.append(e)
        restored += 1
    return merged, restored


def repoint_external_edges(
    session,
    captured: list[dict],
    spec_number: str,
    release: str,
) -> dict:
    """capture된 외부 엣지를 재적재된 동일 sectionNumber Section으로 repoint.

    신규 버전에서 renumber/삭제된 절은 drop + 로그 (CR이 가리키던 절이
    실제로 사라진 경우 — 엣지 유지가 오히려 날조).
    """
    res = {"recreated": 0, "dropped": 0, "dropped_secnums": [], "unmatched": 0, "by_rel": {}}
    if not captured:
        return res

    # 재적재 후 실존 sectionId 집합
    existing = {
        rec["sid"] for rec in session.run(
            "MATCH (sec:Section)-[:BELONGS_TO_SPEC]->"
            "(sp:Spec {specNumber: $spec, specRelease: $release}) "
            "RETURN sec.sectionId AS sid",
            spec=spec_number, release=release,
        )
    }

    groups: dict[tuple[str, str], list[dict]] = {}
    for e in captured:
        sid = f"{spec_number}-{release}-{e['secnum']}"
        rk = e["rel_type"]
        res["by_rel"].setdefault(rk, {"recreated": 0, "dropped": 0, "unmatched": 0})
        if sid not in existing:
            res["dropped"] += 1
            res["by_rel"][rk]["dropped"] += 1
            if e["secnum"] not in res["dropped_secnums"]:
                res["dropped_secnums"].append(e["secnum"])
            continue
        groups.setdefault((rk, e["direction"]), []).append(
            {"eid": e["src_eid"], "label": e.get("src_label"), "sid": sid,
             "props": e["props"]}
        )

    for (rel_type, direction), items in groups.items():
        # 정체 키가 있는 타입은 그 키로 MERGE 한다 — 키 없이 MERGE 하면 평행 엣지가 하나로 합쳐진다.
        keys = EDGE_IDENTITY_KEYS.get(rel_type, ())
        ident = (" {" + ", ".join(f"`{k}`: b.props.`{k}`" for k in keys) + "}") if keys else ""
        if direction == "SRC_OUT":
            merge = f"MERGE (src)-[r:`{rel_type}`{ident}]->(sec)"
        else:
            merge = f"MERGE (sec)-[r:`{rel_type}`{ident}]->(src)"
        for i in range(0, len(items), 500):
            chunk = items[i:i + 500]
            cnt = session.run(
                f"""
                UNWIND $batch AS b
                MATCH (src) WHERE elementId(src) = b.eid
                  AND (b.label IS NULL OR b.label IN labels(src))
                MATCH (sec:Section {{sectionId: b.sid}})
                {merge}
                SET r += b.props
                RETURN count(r) AS n
                """,
                batch=chunk,
            ).single()["n"]
            res["recreated"] += cnt
            res["by_rel"][rel_type]["recreated"] += cnt
            # 절은 있는데 src 노드가 없거나 라벨이 달라 잇지 못한 엣지 — drop 과 따로 센다.
            res["unmatched"] += len(chunk) - cnt
            res["by_rel"][rel_type]["unmatched"] += len(chunk) - cnt
    return res


def find_cover_docx(config: Phase11Config, spec_number: str) -> Path | None:
    """TS-0이 DOCX를 게시하는 입력 디렉토리에서 표지 후보를 선택한다.

    TS-0은 새 문서를 임시 폴더에 준비한 뒤 기존 입력을 교체한다. 여러 파일로
    구성된 ZIP에서는 표지가 별도 파일에 있을 수 있으므로 공통 _find_doc의
    파일 선택 우선순위를 따른다.
    """
    spec_dir = config.get_ts_docx_dir(spec_number)
    if not spec_dir.exists():
        return None
    return _find_doc(spec_dir)


def detect_release_version(docx_path: Path) -> tuple[str | None, str | None]:
    """cover page에서 (release, version) 판정. cover = release 정본.

    "(Release N)" 마커가 제목 줄 끝에 인라인인 cover(예 38.108)는 cover_release가
    못 잡으므로, 같은 cover의 버전 major로 fallback (3GPP 발행 spec은 버전
    major = release 번호; V19.3.0 → Rel-19). major < 15는 draft 번호 체계
    (0.x/1.x/2.x)라 release 추론 불가 → fallback 미적용.
    """
    release, version = cover_release(docx_path), cover_version(docx_path)
    if release is None and version:
        major = _ver_tuple(version)[0]
        if major >= 15:
            release = f"Rel-{major}"
    return release, version


def _ver_tuple(version: str | None) -> tuple[int, int, int]:
    """'19.3.0' → (19, 3, 0). 파싱 불가 컴포넌트는 -1."""
    if not version:
        return (-1, -1, -1)
    parts = []
    for p in version.split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(-1)
    while len(parts) < 3:
        parts.append(-1)
    return tuple(parts[:3])


def existing_source_version(config: Phase11Config, spec_number: str,
                              release: str) -> str | None:
    """TS/{WG}/source/{spec}/{release}/의 현재 버전 (cover 기준). 부재 시 None."""
    rel_dir = TS_DIR / config.wg_name / "source" / spec_number / release
    if not rel_dir.exists():
        return None
    doc = _find_doc(rel_dir)
    return cover_version(doc) if doc else None


def sync_source(
    config: Phase11Config,
    spec_number: str,
    release: str,
    dry_run: bool = False,
) -> dict:
    """입력 디렉토리의 현재 버전 docx 전부를 TS/{WG}/source/{spec}/{release}/로 동기화.

    Phase-3 전체 재파싱과 Phase-7 Release 그룹핑은 이 source 디렉토리를 읽는다.
    새 DOCX를 임시 폴더에 모두 복사한 뒤 교체하고, 남은 이전 판본 파일은
    정리한다. 복사할 DOCX와 파일명 stem이 대응하는 ZIP은 보존한다.
    이 함수는 DOCX만 복사하며, TS-0이 내려받는 ZIP은 수집 임시 폴더에서 관리한다.
    """
    src_dir = config.get_ts_docx_dir(spec_number)
    rel_dir = TS_DIR / config.wg_name / "source" / spec_number / release

    src_files = sorted(
        f for f in src_dir.iterdir()
        if f.is_file() and f.suffix.lower() == ".docx" and not f.name.startswith("~")
    )
    if not src_files:
        raise ValueError(f"동기화할 DOCX가 없음 — 기존 원본 보존: {src_dir}")
    copied_names = {f.name for f in src_files}
    copied_stems = {f.stem for f in src_files}
    stale = []
    if rel_dir.exists():
        for f in sorted(rel_dir.iterdir()):
            if not f.is_file() or f.suffix.lower() not in (".docx", ".doc", ".zip"):
                continue
            if f.name in copied_names:
                continue  # 동일 파일명은 copy2 덮어쓰기
            if f.suffix.lower() == ".zip" and any(
                stem.startswith(f.stem) or f.stem.startswith(stem)
                for stem in copied_stems
            ):
                continue  # 동일 버전 zip 보존 (멀티파트 + _TTCN3 등 부속 아카이브)
            stale.append(f)
    # 지우는 `.doc` 의 변환본은 `derived` 에 산다. 함께 지우지 않으면 두 슬롯을 합쳐 읽는
    # 파서가 구버전 본문을 새 버전과 한 release 에 섞는다(ts_release_slots).
    stale_derived = orphan_conversions(rel_dir, {f.name for f in stale})

    info = {
        "rel_dir": str(rel_dir),
        "copied": [f.name for f in src_files],
        "removed": [f.name for f in stale],
        "removed_derived": [f.name for f in stale_derived],
        "new_release_dir": not rel_dir.exists(),
    }
    if dry_run:
        return info

    rel_dir.mkdir(parents=True, exist_ok=True)
    # 새 판을 다 복사하기 전에 옛 판을 지우면, 복사가 중간에 실패할 때 그 release 본문이
    # 비거나 두 판이 섞인다. 같은 폴더 아래 임시 자리에 새 판을 먼저 모두 복사하고, 바꿀
    # 옛 파일은 옮겨 두었다가 배치가 실패하면 되돌린다. 옛 파일은 배치가 끝난 뒤에만 지운다.
    staging = Path(tempfile.mkdtemp(prefix=".sync-", dir=rel_dir))
    cleanup_staging = True
    try:
        new_dir = staging / "new"
        old_dir = staging / "previous"
        new_dir.mkdir()
        old_dir.mkdir()
        for f in src_files:
            shutil.copy2(f, new_dir / f.name)
        displaced = stale + [rel_dir / f.name for f in src_files if (rel_dir / f.name).exists()]
        moved: list[str] = []
        placed: list[str] = []
        try:
            for f in displaced:
                moved.append(f.name)
                os.replace(f, old_dir / f.name)
            for f in src_files:
                placed.append(f.name)
                os.replace(new_dir / f.name, rel_dir / f.name)
        except BaseException:
            try:
                for name in placed:
                    (rel_dir / name).unlink(missing_ok=True)
                for name in moved:
                    if (old_dir / name).exists():
                        os.replace(old_dir / name, rel_dir / name)
            except BaseException:
                cleanup_staging = False
                logger.exception("TS 원본 복원 실패: 복원용 사본 보존 — %s", staging)
                raise
            raise
        for f in stale_derived:
            f.unlink()
    finally:
        if cleanup_staging:
            shutil.rmtree(staging, ignore_errors=True)
    return info


# (spec, release) 스코프의 구조 노드를 고르는 MATCH — 삭제 순서(TSTable → TSFigure → Section).
# 삭제와 복원용 사본이 같은 범위를 보도록 한 곳에 둔다.
SCOPE_MATCHES = {
    "tables_deleted": (
        "MATCH (t:TSTable)-[:TABLE_IN_SECTION]->(sec)-[:BELONGS_TO_SPEC]->"
        "(sp:Spec {specNumber: $spec, specRelease: $release}) ",
        "t",
    ),
    "figures_deleted": (
        "MATCH (f:TSFigure)-[:FIGURE_IN_SECTION]->(sec)-[:BELONGS_TO_SPEC]->"
        "(sp:Spec {specNumber: $spec, specRelease: $release}) ",
        "f",
    ),
    "sections_deleted": (
        "MATCH (sec:Section)-[:BELONGS_TO_SPEC]->"
        "(sp:Spec {specNumber: $spec, specRelease: $release}) ",
        "sec",
    ),
}

# 복원할 때 적재가 남긴 노드를 찾는 ID 속성. 세 ID 모두 `{spec}-{Rel-NN}-` 로 시작한다.
SCOPE_ID_KEYS = {"Section": "sectionId", "TSTable": "tableId", "TSFigure": "figureId"}


def _cy_name(name: str) -> str:
    """라벨·관계 타입 이름을 Cypher 식별자로 감싼다."""
    return "`" + name.replace("`", "``") + "`"


def snapshot_ts_scope(tx, spec_number: str, release: str) -> dict:
    """삭제 직전 (spec, release) 스코프 구조 노드와 그 노드에 닿은 모든 관계를 떠 둔다.

    삭제와 같은 트랜잭션에서 뜨므로 사본은 지운 것과 정확히 같다. 적재가 끝나기 전에
    실패하면 restore_ts_scope 가 이 사본으로 스코프를 되돌린다.
    """
    params = {"spec": spec_number, "release": release}
    nodes: dict[str, dict] = {}
    for match_clause, var in SCOPE_MATCHES.values():
        for rec in tx.run(
                match_clause + f"RETURN DISTINCT elementId({var}) AS eid, "
                f"labels({var}) AS labels, properties({var}) AS props", **params):
            nodes[rec["eid"]] = {"eid": rec["eid"], "labels": list(rec["labels"]),
                                 "props": rec["props"] or {}}
    rels: dict[str, dict] = {}
    ids = sorted(nodes)
    for i in range(0, len(ids), 500):
        for rec in tx.run(
                "UNWIND $ids AS nid MATCH (n) WHERE elementId(n) = nid "
                "MATCH (n)-[r]-() "
                "RETURN DISTINCT elementId(r) AS rid, type(r) AS type, "
                "elementId(startNode(r)) AS src, labels(startNode(r)) AS src_labels, "
                "elementId(endNode(r)) AS dst, labels(endNode(r)) AS dst_labels, "
                "properties(r) AS props", ids=ids[i:i + 500]):
            rels[rec["rid"]] = {"rid": rec["rid"], "type": rec["type"], "src": rec["src"],
                                "src_labels": list(rec["src_labels"]), "dst": rec["dst"],
                                "dst_labels": list(rec["dst_labels"]),
                                "props": rec["props"] or {}}
    return {"nodes": list(nodes.values()), "rels": list(rels.values())}


def restore_ts_scopes(session, scopes: dict[str, tuple[str, dict]]) -> dict[str, dict]:
    """삭제한 모든 스코프를 한 트랜잭션으로 복원한다.

    모든 노드의 새 elementId를 먼저 확보한 뒤 관계를 복원하여 함께 삭제된
    다른 규격의 끝점도 찾는다. 사본에 중복 수록된 관계는 원래 rid로 식별한다.
    """
    results = {spec: {"nodes": 0, "rels": 0, "rels_unmatched": 0} for spec in scopes}
    with session.begin_transaction() as tx:
        for spec, (release, _) in scopes.items():
            delete_ts_from_kg(tx, spec, release, dry_run=False)
            for label, key in SCOPE_ID_KEYS.items():
                tx.run(f"MATCH (n:{label}) WHERE n.{key} STARTS WITH $prefix DETACH DELETE n",
                       prefix=f"{spec}-{release}-")
        new_eid: dict[str, str] = {}
        nodes: dict[str, tuple[str, dict]] = {}
        for spec, (_, snapshot) in scopes.items():
            for node in snapshot["nodes"]:
                nodes.setdefault(node["eid"], (spec, node))
        by_labels: dict[tuple, list[tuple[str, dict]]] = {}
        for owner, node in nodes.values():
            by_labels.setdefault(tuple(sorted(node["labels"])), []).append((owner, node))
        for labels, items in by_labels.items():
            lab = "".join(":" + _cy_name(x) for x in labels)
            for i in range(0, len(items), 500):
                for rec in tx.run(
                        f"UNWIND $batch AS b CREATE (n{lab}) SET n = b.props "
                        "RETURN b.eid AS old_eid, elementId(n) AS new_eid",
                        batch=[{"eid": node["eid"], "props": node["props"]}
                               for _, node in items[i:i + 500]]):
                    old_eid = rec["old_eid"]
                    new_eid[old_eid] = rec["new_eid"]
                    results[nodes[old_eid][0]]["nodes"] += 1
        seen_rels: set[str] = set()
        by_type: dict[tuple[str, str], list[dict]] = {}
        for spec, (_, snapshot) in scopes.items():
            for rel in snapshot["rels"]:
                rid = rel.get("rid")
                if rid is not None:
                    if rid in seen_rels:
                        continue
                    seen_rels.add(rid)
                by_type.setdefault((spec, rel["type"]), []).append({
                    "src": new_eid.get(rel["src"], rel["src"]), "src_labels": rel["src_labels"],
                    "dst": new_eid.get(rel["dst"], rel["dst"]), "dst_labels": rel["dst_labels"],
                    "props": rel["props"]})
        for (owner, rel_type), items in by_type.items():
            for i in range(0, len(items), 500):
                chunk = items[i:i + 500]
                count = tx.run(
                    "UNWIND $batch AS b "
                    "MATCH (a) WHERE elementId(a) = b.src "
                    "AND all(x IN b.src_labels WHERE x IN labels(a)) "
                    "MATCH (z) WHERE elementId(z) = b.dst "
                    "AND all(x IN b.dst_labels WHERE x IN labels(z)) "
                    f"CREATE (a)-[r:{_cy_name(rel_type)}]->(z) SET r = b.props "
                    "RETURN count(r) AS n", batch=chunk).single()["n"]
                results[owner]["rels"] += count
                results[owner]["rels_unmatched"] += len(chunk) - count
        tx.commit()
    return results


def restore_ts_scope(session, spec_number: str, release: str, snapshot: dict) -> dict:
    """단일 스코프 복원도 전체 스코프 복원과 같은 트랜잭션 계약을 사용한다."""
    return restore_ts_scopes(session, {spec_number: (release, snapshot)})[spec_number]


def restore_deleted_scopes(driver, snapshots: dict[str, dict], plan: dict[str, dict],
                           metrics: dict, cause: str) -> None:
    """모든 삭제 스코프의 노드와 관계를 함께 복원하고 결과를 기록한다.

    관계 수는 중복 사본을 제외한 뒤 처음 수록한 스코프에 귀속한다.
    복원 트랜잭션이 실패하면 전 스코프를 복원 실패 목록에 기록한다.
    """
    restored: dict[str, dict] = {}
    absent: list[str] = []
    if snapshots:
        try:
            with driver.session() as session:
                restored = restore_ts_scopes(session, {
                    spec: (plan[spec]["release"], snapshot) for spec, snapshot in snapshots.items()})
            for spec, result in restored.items():
                print(f"    {spec} ({plan[spec]['release']}): 삭제 직전 상태로 복원 — "
                      f"노드 {result['nodes']}, 관계 {result['rels']}, "
                      f"잇지 못한 관계 {result['rels_unmatched']}")
        except Exception as exc:
            logger.exception("TS-1 전체 스코프 복원 실패")
            absent = list(snapshots)
            print(f"    ERROR: 삭제 스코프 전체 복원 실패 — {exc}")
    metrics["kg_restored_scopes"] = restored
    metrics["kg_absent_scopes"] = absent
    note = f"{cause} — 지운 스코프 {len(restored)}/{len(snapshots)} 복원"
    if absent:
        note += f", 복원 실패로 KG 에서 비어 있음: {', '.join(absent)}"
    metrics["reason"] = f"{metrics['reason']}; {note}" if metrics.get("reason") else note


def delete_ts_from_kg(
    session,
    spec_number: str,
    release: str,
    dry_run: bool = False,
) -> dict[str, int]:
    """기존 TS 구조 노드 삭제 — (spec, release) 스코프. Spec §3 TS-1 멱등 전략.

    Section은 release-변형 Spec(specNumber+specRelease)에 BELONGS_TO_SPEC.
    release 무스코프 삭제는 전 release 변형을 파괴하므로 금지.
    삭제 순서: TSTable → TSFigure → Section (관계 의존성 순서)
    session 자리에 트랜잭션을 넘기면 세 삭제가 함께 커밋되거나 함께 되돌아간다.
    """
    if not dry_run:
        require_unbound_sections(session, spec_number, release)
    counts = {"tables_deleted": 0, "figures_deleted": 0, "sections_deleted": 0}
    params = {"spec": spec_number, "release": release}

    for key, (match_clause, var) in SCOPE_MATCHES.items():
        if dry_run:
            cypher = match_clause + f"RETURN count({var}) AS cnt"
        else:
            cypher = match_clause + f"DETACH DELETE {var} RETURN count({var}) AS cnt"
        counts[key] = session.run(cypher, **params).single()["cnt"]

    return counts


def run_release_parse(config: Phase11Config) -> bool:
    """Phase-3 release-aware 전체 재파싱 subprocess (WG-aware).

    TS/{WG}/source/*/Rel-* 전체를 재파싱하여 ts_{spec}_{release}.json +
    parse_summary_release.json을 재생성 — reference 우주 일관성 보장.
    """
    script = config.phase_script(3, "ts-parser", "parse_ts_docx.py")
    result = subprocess.run(
        [sys.executable, str(script), "--wg", config.wg_name],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=3600,
    )
    if result.returncode != 0:
        print(f"  ERROR: release-aware 파싱 실패: {result.stderr[:500]}")
        return False
    return True


def run_jsonld_generation(config: Phase11Config) -> bool:
    """Phase-3 JSON-LD 생성 subprocess 실행 (WG-aware, release-키 glob)."""
    script = config.phase_script(3, "ts-parser", "generate_ts_jsonld.py")
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=1800,
    )
    if result.returncode != 0:
        print(f"  ERROR: JSON-LD 생성 실패: {result.stderr[:500]}")
        return False
    return True


def run_neo4j_load(config: Phase11Config) -> bool:
    """Phase-3 Neo4j 적재 subprocess 실행 (WG-aware, release-aware 로더)."""
    from common.operation_targets import child_environment
    script = config.phase_script(3, "neo4j", "01_load_ts_structure.py")
    result = subprocess.run(
        [sys.executable, str(script), "--neo4j-uri", config.neo4j_uri],
        cwd=str(PROJECT_ROOT),
        env=child_environment(config),
        capture_output=True,
        text=True,
        timeout=1800,
    )
    if result.returncode != 0:
        print(f"  ERROR: Neo4j 적재 실패: {result.stderr[:500]}")
        return False
    return True


def run_ts_kg(
    config: Phase11Config,
    state: Phase11StateManager,
    targets: list[str] | None = None,
    dry_run: bool = False,
) -> dict:
    """Task TS-1 실행 (release-aware).

    Args:
        config: Phase-11 설정
        state: Phase-11 상태 관리자
        targets: 대상 TS 번호 목록 (None이면 전체 scope)
        dry_run: True이면 release 판정·삭제 대상 카운트·동기화 계획만 보고

    Returns:
        실행 결과 메트릭 dict
    """
    specs = config.ts_scope_specs if targets is None else targets
    start_time = datetime.now(timezone.utc)

    metrics = {
        "status": "SUCCESS",
        "processed_specs": [],
        "skipped_specs": [],
        "failed_specs": [],
        "releases": {},
        "source_sync": {},
        "external_edges": {},
        "kg_sections_deleted": 0,
        "kg_sections_created": 0,
        "kg_tables_deleted": 0,
        "kg_tables_created": 0,
        "kg_figures_deleted": 0,
        "kg_figures_created": 0,
        "start_time": start_time.isoformat(),
    }

    print(f"\n{'=' * 60}")
    print(f"Task TS-1: TS 구조 KG 반영 — release-aware ({'DRY-RUN' if dry_run else 'LIVE'})")
    print(f"  대상: {len(specs)}건 — {', '.join(specs)}")
    print(f"{'=' * 60}\n")

    if not specs:
        metrics["status"] = "NO_DATA"
        return metrics
    PARSED_DIR = config.parsed_dir("ts")

    # Neo4j 연결
    driver = GraphDatabase.driver(
        config.neo4j_uri,
        auth=(config.neo4j_user, config.neo4j_password),
    )
    try:
        driver.verify_connectivity()

        # === Phase 1: release 판정 + source 동기화 + capture + (spec, release) 스코프 삭제 ===
        plan: dict[str, dict] = {}  # spec → {release, version}
        captured_by_spec: dict[str, list[dict]] = {}

        for i, spec in enumerate(specs, 1):
            print(f"  [{i}/{len(specs)}] {spec}")

            docx_path = find_cover_docx(config, spec)
            if docx_path is None:
                print(f"    SKIP: DOCX 파일 없음 ({config.get_ts_docx_dir(spec)})")
                metrics["skipped_specs"].append(spec)
                continue

            # cover 판정 — 1차 후보 실패 시 디렉토리 내 다른 docx 순회
            # (draft TDoc 동봉 zip은 cover/본문/표지문서 파일명이 비표준)
            release, version = detect_release_version(docx_path)
            if not release:
                spec_dir = config.get_ts_docx_dir(spec)
                for cand in sorted(spec_dir.glob("*.docx")):
                    if cand == docx_path or cand.name.startswith("~"):
                        continue
                    r, v = detect_release_version(cand)
                    if r:
                        docx_path, release, version = cand, r, v
                        break
            if not release:
                print(f"    ERROR: cover page에서 release 판정 실패 — {docx_path.name}")
                metrics["failed_specs"].append(spec)
                continue

            # 버전 판정 불가: release만으로는 다운그레이드 비교 불가 → 보수적 미반영
            if version is None:
                print(f"    SKIP: cover에서 버전 판정 불가 — 보수적 미반영 "
                      f"({docx_path.name})")
                metrics["skipped_specs"].append(spec)
                continue

            # draft 가드: major < 15 = 미발행 draft 번호 체계(0.x/1.x/2.x) —
            # release-aware corpus는 발행판 기준이므로 미반영 (corpus scope 결정 보존)
            if _ver_tuple(version)[0] < 15:
                print(f"    SKIP: draft 버전 V{version} — 발행판 아님, "
                      f"release-aware corpus 미반영 ({docx_path.name})")
                metrics["skipped_specs"].append(spec)
                continue

            # 다운그레이드 가드: source에 더 최신 버전이 있으면 입력이 stale
            # (TS-0 미실행 등) — 덮어쓰면 corpus 회귀이므로 거부
            existing_ver = existing_source_version(config, spec, release)
            if existing_ver and _ver_tuple(existing_ver) > _ver_tuple(version):
                print(f"    SKIP: source {release}가 더 최신 (V{existing_ver} > "
                      f"V{version}) — 입력 stale, 다운그레이드 거부. TS-0 재실행 필요")
                metrics["skipped_specs"].append(spec)
                continue

            print(f"    release={release} version={version or 'unknown'} ({docx_path.name})")
            metrics["releases"][spec] = {"release": release, "version": version or "unknown"}

            # Reviewed source bindings must be reassessed before replacing their edition.
            if not dry_run:
                try:
                    with driver.session() as session:
                        require_unbound_sections(session, spec, release)
                except ValueError as exc:
                    print(f"    ERROR: {exc}")
                    metrics["failed_specs"].append(spec)
                    continue

            # source 동기화 (canonical SoT)
            if not dry_run:
                state.reopen_ts(spec)
            sync_info = sync_source(config, spec, release, dry_run=dry_run)
            metrics["source_sync"][spec] = sync_info
            tag = " (신규 release 디렉토리)" if sync_info["new_release_dir"] else ""
            print(f"    source 동기화{tag}: +{len(sync_info['copied'])} docx, "
                  f"-{len(sync_info['removed'])} 구파일")

            # 외부 엣지 capture (삭제 전; 재적재 후 repoint)
            try:
                with driver.session() as session:
                    current = capture_external_edges(session, spec, release)
                cap_path, pending_path = edge_capture_paths(config, spec, release)
                captured, restored = merge_pending_capture(current, pending_path)
                metrics["external_edges"][spec] = {"captured": len(current),
                                                   "restored_from_pending": restored}
                captured_by_spec[spec] = captured
                print(f"    외부 엣지 capture: {len(current)}건")
                if restored:
                    print(f"    앞선 실행이 삭제 뒤 끊김 — pending 에서 {restored}건 복원 대상 추가 "
                          f"({pending_path.name})")
                if not dry_run and captured:
                    cap_path.parent.mkdir(parents=True, exist_ok=True)
                    write_json_atomic(cap_path, captured, indent=1)
            except Exception as e:
                print(f"    ERROR: 외부 엣지 capture 실패 — {e}")
                metrics["failed_specs"].append(spec)
                continue

            # KG 스코프 삭제 대상 카운트 (실삭제는 재파싱 성공 후 Phase 2b —
            # 재파싱 실패/중단 시 KG 무손상 보장, 부재 창 = [삭제→적재] 인접 구간만)
            try:
                with driver.session() as session:
                    del_counts = delete_ts_from_kg(session, spec, release, dry_run=True)
                    print(f"    삭제 예정({release} 스코프): {del_counts['sections_deleted']} sections, "
                          f"{del_counts['tables_deleted']} tables, "
                          f"{del_counts['figures_deleted']} figures")
                    if dry_run:
                        metrics["kg_sections_deleted"] += del_counts["sections_deleted"]
                        metrics["kg_tables_deleted"] += del_counts["tables_deleted"]
                        metrics["kg_figures_deleted"] += del_counts["figures_deleted"]
            except Exception as e:
                print(f"    ERROR: KG 삭제 대상 조회 실패 — {e}")
                metrics["failed_specs"].append(spec)
                continue

            plan[spec] = {"release": release, "version": version or "unknown"}
            metrics["processed_specs"].append(spec)

        if not plan:
            print("\n  처리할 TS가 없습니다.")
            # 모든 spec 이 실패해 계획이 빈 것은 할 일이 없는 것과 다르다.
            metrics["status"] = "FAILED" if metrics["failed_specs"] else "NO_DATA"
            return metrics

        # 일부 spec 만 실패해도 상태가 SUCCESS 로 남으면 상위 파이프라인이 그 실패를 모른다.
        if metrics["failed_specs"]:
            metrics["status"] = "PARTIAL"

        if dry_run:
            print("\n  DRY-RUN: source 동기화/재파싱/JSON-LD/Neo4j 적재 건너뜀")
            metrics["end_time"] = datetime.now(timezone.utc).isoformat()
            return metrics

        # === Phase 2: phase-3 release-aware 전체 재파싱 (subprocess) ===
        print("\n  release-aware 재파싱 중 (전체 — reference 우주 일관성)...")
        if not run_release_parse(config):
            metrics["status"] = "FAILED"
            return metrics

        # 갱신 spec의 release-키 파싱 산출 존재 검증
        for spec, info in plan.items():
            out_path = PARSED_DIR / f"ts_{spec}_{info['release']}.json"
            if not out_path.exists():
                print(f"  ERROR: 파싱 산출 부재 — {out_path.name}")
                metrics["status"] = "FAILED"
                return metrics
            with open(out_path, encoding="utf-8") as f:
                parsed = json.load(f)
            stats = parsed.get("stats") if isinstance(parsed, dict) else None
            sections = parsed.get("sections") if isinstance(parsed, dict) else None
            section_count = stats.get("sections") if isinstance(stats, dict) else None
            # Phase-3 to_output_dict의 대상·목록·정확한 정수 개수 계약을 확인한다.
            # 참인 문자열/음수/bool이나 목록과 다른 통계로 기존 스코프를 지우지 않는다.
            if (not isinstance(parsed, dict)
                    or parsed.get("spec_number") != spec
                    or parsed.get("release") != info["release"]
                    or type(section_count) is not int or section_count <= 0
                    or not isinstance(sections, list) or len(sections) != section_count):
                print(f"  ERROR: 파싱 산출의 대상·절 목록·개수 불일치 — {out_path.name}, 기존 KG 보존")
                metrics["status"] = "FAILED"
                return metrics
            print(f"    {out_path.name}: sec={stats.get('sections')} "
                  f"tbl={stats.get('tables')} fig={stats.get('figures')}")
        print("    재파싱 완료")

        # === Phase 3: JSON-LD 생성 (subprocess, 전체) ===
        # JSON-LD 는 재파싱 산출만 읽고 KG 를 읽지 않는다. 실패할 수 있는 준비이므로 KG 삭제 전에 끝내,
        # 실패하면 기존 KG 가 그대로 남게 한다.
        print("  JSON-LD 생성 중...")
        if not run_jsonld_generation(config):
            metrics["status"] = "FAILED"
            return metrics
        print("    JSON-LD 생성 완료")
        reference_inputs = validate_ts_inputs(config, PROJECT_ROOT, driver)
        if not reference_inputs:
            metrics["status"] = "FAILED"
            return metrics
        if isinstance(reference_inputs, dict):
            metrics["reference_inputs"] = reference_inputs

        # 여기서부터는 KG 를 지운 뒤라, 예외로 끊기면 상위 파이프라인이 어느 spec 의 KG 가 비었는지
        # 모른 채 지난 실행의 완료 표시가 남는다. 예외를 결과로 돌려 맡은 spec(processed_specs)을
        # 실패로 적게 한다.
        # 적재가 끝나기 전에 실패하면 지운 스코프를 삭제 직전 사본(snapshots)으로 되돌린다.
        # 사본은 실패했을 때만 쓰므로 성공한 실행의 결과는 그대로다.
        snapshots: dict[str, dict] = {}
        loaded = False
        try:
            # === Phase 2b: (spec, release) 스코프 KG 삭제 (재파싱 성공 확인 후) ===
            print("  KG 스코프 삭제 중...")
            with driver.session() as session:
                for spec, info in plan.items():
                    # 삭제 직전에 pending 을 쓴다. 이 뒤에 끊기면 다음 실행이 이것으로 복원한다.
                    captured = captured_by_spec.get(spec, [])
                    if captured:
                        _, pending_path = edge_capture_paths(config, spec, info["release"])
                        pending_path.parent.mkdir(parents=True, exist_ok=True)
                        write_json_atomic(pending_path, captured, indent=1)
                    # 사본과 삭제를 한 트랜잭션에 둔다. 도중에 끊기면 함께 되돌아가고,
                    # 커밋된 삭제에는 언제나 같은 범위의 사본이 있다.
                    with session.begin_transaction() as tx:
                        snapshot = snapshot_ts_scope(tx, spec, info["release"])
                        del_counts = delete_ts_from_kg(tx, spec, info["release"], dry_run=False)
                        # Register before commit: interruption may arrive after the server
                        # commits and before the client returns from commit().
                        snapshots[spec] = snapshot
                        tx.commit()
                    metrics["kg_sections_deleted"] += del_counts["sections_deleted"]
                    metrics["kg_tables_deleted"] += del_counts["tables_deleted"]
                    metrics["kg_figures_deleted"] += del_counts["figures_deleted"]
                    print(f"    {spec} ({info['release']}): {del_counts['sections_deleted']} sections, "
                          f"{del_counts['tables_deleted']} tables, "
                          f"{del_counts['figures_deleted']} figures 삭제")

            # === Phase 4: Neo4j 적재 (subprocess, 전체 MERGE) ===
            print("  Neo4j 적재 중...")
            if not run_neo4j_load(config):
                metrics["status"] = "FAILED"
                restore_deleted_scopes(driver, snapshots, plan, metrics, "Neo4j 적재 실패")
                return metrics
            loaded = True
            print("    Neo4j 적재 완료")

            # === Phase 5: 외부 엣지 repoint (CR/TR/Feature/Entity → 신규 Section) ===
            print("  외부 엣지 repoint 중...")
            with driver.session() as session:
                for spec, info in plan.items():
                    captured = captured_by_spec.get(spec, [])
                    rp = repoint_external_edges(session, captured, spec, info["release"])
                    _, pending_path = edge_capture_paths(config, spec, info["release"])
                    if not rp["unmatched"]:
                        pending_path.unlink(missing_ok=True)
                    metrics["external_edges"].setdefault(spec, {})
                    metrics["external_edges"][spec].update({
                        "recreated": rp["recreated"],
                        "dropped": rp["dropped"],
                        "unmatched": rp["unmatched"],
                        "by_rel": rp["by_rel"],
                    })
                    msg = f"    {spec}: {rp['recreated']} repoint"
                    if rp["dropped"]:
                        msg += (f", {rp['dropped']} drop "
                                f"(신규 버전에서 소멸/renumber된 절: {rp['dropped_secnums']})")
                    if rp["unmatched"]:
                        msg += f", {rp['unmatched']} 미연결 (src 노드 부재 또는 라벨 불일치)"
                    print(msg)
                    if rp["unmatched"]:
                        metrics["status"] = "FAILED"
                        metrics["failed_specs"].append(spec)
                        metrics["reason"] = (
                            f"{spec}: 외부 관계 {rp['unmatched']}건 미연결 — "
                            f"재시도 기록 보존: {pending_path.name}")
                        return metrics

            # === Phase 6: 적재 후 (spec, release) 스코프 카운트 ===
            with driver.session() as session:
                for spec, info in plan.items():
                    params = {"spec": spec, "release": info["release"]}
                    cnt = session.run(
                        "MATCH (sec:Section)-[:BELONGS_TO_SPEC]->"
                        "(sp:Spec {specNumber: $spec, specRelease: $release}) "
                        "RETURN count(sec) AS cnt", **params).single()["cnt"]
                    metrics["kg_sections_created"] += cnt

                    metrics["kg_tables_created"] += session.run(
                        "MATCH (t:TSTable)-[:TABLE_IN_SECTION]->(sec)-[:BELONGS_TO_SPEC]->"
                        "(sp:Spec {specNumber: $spec, specRelease: $release}) "
                        "RETURN count(t) AS cnt", **params).single()["cnt"]

                    metrics["kg_figures_created"] += session.run(
                        "MATCH (f:TSFigure)-[:FIGURE_IN_SECTION]->(sec)-[:BELONGS_TO_SPEC]->"
                        "(sp:Spec {specNumber: $spec, specRelease: $release}) "
                        "RETURN count(f) AS cnt", **params).single()["cnt"]
        except BaseException as e:
            logger.exception("TS-1 KG 삭제 뒤 단계에서 예외")
            metrics["status"] = "FAILED"
            metrics["reason"] = f"TS-1 KG 삭제 뒤 예외: {type(e).__name__}: {e}"
            if not loaded:
                restore_deleted_scopes(driver, snapshots, plan, metrics, "적재 완료 전 예외")
            if not isinstance(e, Exception):
                raise
            return metrics


        # 적재 중 참조·재파싱 입력이 바뀌면 완료로 기록하지 않는다.
        if isinstance(reference_inputs, dict):
            from ts_update_references import reference_checkpoint
            try:
                if reference_checkpoint(PROJECT_ROOT, config.wg_name) != reference_inputs:
                    raise ValueError("TS 추가 참조 checkpoint가 적재 중 바뀌었다")
            except Exception as error:
                metrics["status"] = "FAILED"
                metrics["reason"] = f"TS 추가 참조 완료 검사 실패: {type(error).__name__}: {error}"
                return metrics

        # 상태 기록 (per-spec)
        for spec, info in plan.items():
            result = {"version": info["version"], "release": info["release"]}
            if isinstance(reference_inputs, dict):
                result["reference_inputs"] = reference_inputs
            state.complete_ts_task(spec, 1, result)

        metrics["end_time"] = datetime.now(timezone.utc).isoformat()
        print(f"\n  Task TS-1 완료: {len(metrics['processed_specs'])}건 처리")
        return metrics
    finally:
        driver.close()
