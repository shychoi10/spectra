#!/usr/bin/env python3
"""파싱 디렉터리의 TDoc이 Neo4j에서 같은 회의에 연결되는지 검사한다.

원래 목록 워크북을 다시 파싱하지 않고 파싱 디렉터리와 적재본을 직접 대조한다.
본문의 존재·가독성은 check_parsed_content_legibility.py에서 별도로 확인한다.

파싱 폴더의 회의가 KG에 없으면 unknown_meeting, 회의는 있지만 해당 TDoc이
다른 회의에만 있으면 misattributed, 어느 회의에도 없으면 absent로 분류한다.
결과는 정규화한 회의 이름과 TDoc 번호를 함께 기록한다.

회의 이름은 영숫자만 남기고 소문자로 변환한다. 전자회의를 나타내는 e는 보존하며,
서로 다른 폴더가 같은 정규화 이름이 되면 그 원래 이름들을 출력한다.

첨부 문서 번호는 같은 회의의 고유한 KG 부모 노드와 실제 패키지 근거가 함께 있을 때
부모 TDoc으로 설명한다. 파서가 선택한 파일이 부모 패키지 안에도 같은 바이트로
존재하는지 확인하며, 번호 접미사나 같은 파일 이름만으로 이 예외를 적용하지 않는다.

파싱 디렉터리 부재·WG별 검사 대상 0건·접속 오류는 실패한다. --freeze는 현재
차이의 식별자를 로컬 baseline으로 저장한다. 일반 실행에서 식별자나 관측 WG가
바뀌면 실패하므로 baseline 일치는 기록된 차이가 그대로라는 의미다.

사용:
    python3 check_kg_parsed_tdoc_parity.py
    python3 check_kg_parsed_tdoc_parity.py --freeze
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

from neo4j import GraphDatabase, READ_ACCESS

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402
from tdoc_number import parent_tdoc_number  # noqa: E402

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 자격증명은 공용 credentials 모듈의 환경변수·.env 읽기 규칙을 사용한다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
PARSED_ROOT = PROJECT_ROOT / "vectordb" / "parsed" / "tdocs"
BASELINE = PROJECT_ROOT / "docs" / "common" / "baselines" / "kg_parsed_tdoc_parity_baseline.json"
#: WG별 포트는 axis 레지스트리에서 조회한다.
COVERED_TSGS = ("RAN",)
BOLT_PORTS = axis.bolt_ports(COVERED_TSGS)

CLASSES = ("absent", "misattributed", "unknown_meeting")
LABEL = {
    "absent": "KG 어디에도 없음",
    "misattributed": "KG 에 있으나 다른 회의",
    "unknown_meeting": "KG 가 모르는 회의",
}


def fold(name: str) -> str:
    """구분자·대소문자 차이를 정규화하되 전자회의 표시 e는 보존한다."""
    return re.sub(r"[^a-z0-9]", "", (name or "").strip().lower())


def kg_meetings(wg: str) -> tuple[dict[str, set[str]], dict[str, dict[str, set[str]]]]:
    pw = credentials.neo4j_password()
    driver = GraphDatabase.driver(f"bolt://localhost:{BOLT_PORTS[wg]}", auth=("neo4j", pw))
    try:
        with driver.session(default_access_mode=READ_ACCESS) as session:
            rows = session.run(
                "MATCH (t:Tdoc) OPTIONAL MATCH (t)-[:PRESENTED_AT]->(m:Meeting) "
                "RETURN m.meetingNumber AS meeting, t.tdocNumber AS tdoc, elementId(t) AS node"
            ).data()
    finally:
        driver.close()
    out: dict[str, set[str]] = {}
    owners: dict[str, dict[str, set[str]]] = {}
    for row in rows:
        number = (row["tdoc"] or "").strip()
        meetings = owners.setdefault(number, {}).setdefault(row["node"], set())
        if row["meeting"] is not None:
            key = fold(row["meeting"])
            meetings.add(key)
            out.setdefault(key, set()).add(number)
    return out, owners


def parsed_meetings(wg: str) -> tuple[dict[str, set[str]], dict[str, list[str]]]:
    """회의별 TDoc 집합과 같은 정규화 이름을 갖는 원래 폴더 목록을 반환한다."""
    tree: dict[str, set[str]] = {}
    origins: dict[str, list[str]] = {}
    root = PARSED_ROOT / wg
    if not root.is_dir():
        raise ValueError(f"파싱 트리 디렉터리가 없다: {root}")
    for meeting_dir in sorted(root.iterdir()):
        if not meeting_dir.is_dir():
            continue
        key = fold(meeting_dir.name)
        origins.setdefault(key, []).append(meeting_dir.name)
        tree.setdefault(key, set()).update(d.name for d in meeting_dir.iterdir() if d.is_dir())
    return tree, {k: v for k, v in origins.items() if len(v) > 1}



# Phase 6 keeps a suffix output identity but resolves its KG metadata through
# parent_tdoc_number. A suffix alone is insufficient ownership evidence.
_PARSERS = {}


def _phase6_parser(wg: str):
    if wg not in _PARSERS:
        path = axis.tree_path("scripts", wg=wg, phase=6, root=PROJECT_ROOT) / "tdoc-parser" / "parse_tdoc_lib.py"
        spec = importlib.util.spec_from_file_location(f"_parity_{wg}_phase6", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        _PARSERS[wg] = module
    return _PARSERS[wg]


def _file_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _output_header(path: Path) -> dict:
    """Read the header before chunks in the Phase 6 OutputGenerator format.

    Chunk content is not decoded. Unexpected layout is evidence absence and
    cannot authorize an ownership fallback.
    """
    before = []
    with path.open(encoding="utf-8") as source:
        for line in source:
            if line.strip().startswith('"chunks":'):
                return json.loads("".join(before).rstrip().rstrip(",") + "}")
            before.append(line)
    raise ValueError("Phase 6 header/chunks boundary absent")


def attachment_owner(wg: str, meeting: str, unit: str, owners) -> tuple[str | None, str]:
    """Resolve only a unique same-meeting KG parent with physical package proof.

    Direct KG identities are handled before this function. A copied basename,
    an unknown/duplicate parent, another meeting, or missing package evidence
    leaves the original discrepancy blocking.
    """
    parent = parent_tdoc_number(unit)
    if not parent or not re.fullmatch(rf"R{wg.removeprefix('RAN')}-[0-9]+", parent):
        return None, "no own-WG canonical parent"
    nodes = owners.get(parent, {})
    if len(nodes) != 1 or next(iter(nodes.values())) != {meeting}:
        return None, "parent node or meeting is not unique"
    try:
        folders = [p for p in (PARSED_ROOT / wg).iterdir() if p.is_dir() and fold(p.name) == meeting]
        if len(folders) != 1:
            return None, "parsed meeting origin is ambiguous"
        output = folders[0] / unit / "chunks.json"
        header = _output_header(output)
        metadata = header.get("metadata", {})
        if (header.get("tdocNumber") != unit or metadata.get("tdocNumber") != unit
                or fold(header.get("meetingId")) != meeting or fold(metadata.get("meetingId")) != meeting):
            return None, "parsed header identity disagrees"
        parser = _phase6_parser(wg)
        base = axis.tree_path("corpus", wg=wg, doc_type="meetings", slot="derived", root=PROJECT_ROOT)
        meetings = [p for p in base.iterdir() if p.is_dir() and fold(parser.convert_meeting_id(p.name, wg)) == meeting]
        if len(meetings) != 1:
            return None, "source meeting origin is ambiguous"
        docs = meetings[0] / "Docs"
        parent_dirs = [p for p in docs.iterdir() if p.is_dir() and parser.tdoc_number_of(p.name) == parent]
        if len(parent_dirs) != 1:
            return None, "source parent directory is ambiguous"
        direct = parser.tdoc_dir_for(docs, unit)
        if direct is None:
            return None, "source unit is absent"
        selected = parser.tdoc_documents(direct)
        if not selected:
            return None, "producer selects no attachment document"
        for source in selected:
            nested = parent_dirs[0] / direct.name / source.relative_to(direct)
            if not nested.is_file() or _file_sha(source) != _file_sha(nested):
                return None, "selected source is not byte-identical inside parent package"
        return parent, "selected source verified inside unique same-meeting parent package"
    except Exception as exc:
        return None, f"parent evidence unavailable: {type(exc).__name__}: {exc}"


def survey() -> dict[str, dict[str, list[str]]]:
    observed: dict[str, dict[str, list[str]]] = {}
    observed_tdocs = 0
    for wg in BOLT_PORTS:
        tree, collisions = parsed_meetings(wg)
        if not any(tree.values()):
            raise RuntimeError(f"검사한 파싱 TDoc 신원이 0건입니다: {wg}")
        kg, owners = kg_meetings(wg)
        kg_any = set().union(*kg.values()) if kg else set()

        found = {cls: [] for cls in CLASSES}
        for meeting in sorted(tree):
            if meeting not in kg:
                found["unknown_meeting"].extend(f"{meeting}/{t}" for t in sorted(tree[meeting]))
                continue
            for tdoc in sorted(tree[meeting] - kg[meeting]):
                if tdoc not in owners and parent_tdoc_number(tdoc):
                    parent, reason = attachment_owner(wg, meeting, tdoc, owners)
                    if parent is not None:
                        print(f"     부모 KG 신원으로 설명: {meeting}/{tdoc} → {parent} ({reason})")
                        continue
                    print(f"     부모 근거 미확인: {meeting}/{tdoc} ({reason})")
                cls = "misattributed" if tdoc in kg_any else "absent"
                found[cls].append(f"{meeting}/{tdoc}")

        total = sum(len(v) for v in found.values())
        tree_n = sum(len(v) for v in tree.values())
        observed_tdocs += tree_n
        mark = "✅" if total == 0 else "🔴"
        print(
            f"{mark} [{wg}] 회의 KG {len(kg)} / 트리 {len(tree)} · 트리 TDoc {tree_n:,} · "
            + " · ".join(f"{LABEL[c]} {len(found[c]):,}" for c in CLASSES)
        )
        for cls in CLASSES:
            if found[cls]:
                print(f"     {LABEL[cls]}: {', '.join(found[cls][:5])}" + (" …" if len(found[cls]) > 5 else ""))
        for key, names in sorted(collisions.items()):
            print(f"     ↩ 접기로 한 이름이 된 폴더 — {key}: {', '.join(names)}")

        observed[wg] = {c: found[c] for c in CLASSES if found[c]}
    if not observed_tdocs:
        raise RuntimeError("검사한 파싱 TDoc 신원이 0건입니다")
    return observed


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
    observed = survey()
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

    print(f"\n✅ KG 가 설명하지 못하는 파싱본 {total:,}건이 baseline 과 동일 — 새 어긋남 없음")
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
