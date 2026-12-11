#!/usr/bin/env python3
"""파싱 트리와 TDoc 컬렉션의 청크 신원을 대조한다.

파싱 트리의 청크에서 로더와 같은 point id를 계산하고, 컬렉션의 실제 id와 비교한다.
고아·결손·빈 본문 적재·문서 내 chunkIndex 중복을 보고한다. 회의 간 번호 재사용은
본문과 ``tdoc_ownership.DECLARED_OWNER``의 선택 규칙을 함께 확인한다.

입력 파일을 읽거나 파싱하지 못한 경우에는 해당 경로를 보고하며 검사를 실패로 처리한다.
전체 파싱 트리와 선택한 컬렉션을 읽는 검사이므로 무결성 묶음의 ``--with-parity``로
실행한다. 소량 회귀 검사는 ``test_check_vdb_tree_parity.py``에서 실행할 수 있다.

Usage:
    python3 check_vdb_tree_parity.py --wg RAN5
    python3 check_vdb_tree_parity.py --wg RAN1 --wg RAN2 --json OUT.json

``--wg``를 생략하면 현재 COVERED_TSGS의 모든 WG를 검사한다.
Exit: 0 = 신원 집합 일치 / 1 = 불일치 또는 관측 실패
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
PARSED_BASE = PROJECT_ROOT / "vectordb" / "parsed" / "tdocs"

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_json_atomic  # noqa: E402

#: 이 게이트가 판정하는 TSG. **사유**: tdoc 컬렉션이 아직 RAN 에만 실려 있다.
#: 다른 TSG 의 컬렉션이 실리면 여기에 이름을 더한다 — WG 목록을 다시 적지 않는다.
COVERED_TSGS = ("RAN",)
WGS = list(axis.wgs_in(COVERED_TSGS))
QDRANT_URL = "http://localhost:6333"

# 회의 간 같은 TDoc 번호를 처리할 때는 적재기와 동일한 회의 선택 규칙을 사용한다.
# `tdoc_ownership.DECLARED_OWNER`에 선택 회의와 근거를 함께 기록한다.
# 이 파일에 별도 선택 규칙을 복제하지 않는다.
from tdoc_ownership import DECLARED_OWNER  # noqa: E402


def point_id(tdoc_number: str, chunk_index) -> int:
    """로더의 id 유도식. 회귀 검사에서 다섯 WG의 실제 함수와 대조한다."""
    return int(hashlib.md5(f"{tdoc_number}_{chunk_index}".encode()).hexdigest()[:16], 16)


def _read_chunks(path: Path) -> dict:
    """로더가 사용하는 문서·청크 필드의 형식을 검사한다."""
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or not isinstance(value.get("chunks"), list):
        raise ValueError("chunks는 배열이어야 합니다")
    number = value.get("tdocNumber", path.parent.name)
    if not isinstance(number, str) or not number.strip():
        raise ValueError("tdocNumber는 비어 있지 않은 문자열이어야 합니다")
    for chunk in value["chunks"]:
        if not isinstance(chunk, dict):
            raise ValueError("청크는 객체여야 합니다")
        index = chunk.get("chunkIndex", 0)
        if type(index) is not int or index < 0:
            raise ValueError("chunkIndex는 0 이상의 정수여야 합니다")
        if chunk.get("content") is not None and not isinstance(chunk["content"], str):
            raise ValueError("content는 문자열 또는 null이어야 합니다")
    return value


def scan_tree(wg_base: Path, *, ownership: dict | None = None):
    """(ID별 회의/문서/청크 위치, 빈 본문 ID, 읽기 실패 목록, ID 중복 목록).

    ownership를 전달하면 로더의 회의 선택에 따라 제외할 ID를 함께 수집한다.
    위치·빈 본문 판정은 선언된 회의의 사본을 우선하고 중복은 모든 사본에서 기록한다.
    동일 chunkIndex로 계산한 ID는 집합에서 하나로 합쳐지므로, 집합 대조와 별도로
    중복을 기록해야 같은 ID를 가진 여러 청크의 덮어쓰기를 식별할 수 있다.
    """
    where: dict[int, str] = {}
    empty: set[int] = set()
    unread: list[str] = []
    collide: list[dict] = []
    # 선언된 번호의 소수 사본만 따로 수집한다. 전체 트리의 두 번째 순회는 피한다.
    copies: dict[str, dict[str, set[int]]] = {}
    owner_labels: dict[int, str] = {}
    owner_empty: dict[int, bool] = {}
    if ownership is not None:
        ownership.clear()
        ownership["excluded"] = set()
    if not wg_base.is_dir():
        return where, empty, [f"파싱 트리 부재: {wg_base}"], collide
    for meeting_dir in sorted(wg_base.iterdir()):
        if not meeting_dir.is_dir():
            continue
        for tdoc_dir in sorted(meeting_dir.iterdir()):
            f = tdoc_dir / "chunks.json"
            if not f.is_file():
                continue
            try:
                o = _read_chunks(f)
            except (OSError, UnicodeError, ValueError) as e:
                # 읽기 실패를 빈 입력으로 처리하면 해당 문서의 적재 ID를 잘못된 추가 ID로 분류한다.
                unread.append(f"{meeting_dir.name}/{tdoc_dir.name}: {e}")
                continue
            tn = o.get("tdocNumber", tdoc_dir.name)
            owner = DECLARED_OWNER.get(tn)
            if owner is not None:
                copies.setdefault(tn, {}).setdefault(meeting_dir.name, set())
            for c in o.get("chunks", []):
                idx = c.get("chunkIndex", 0)
                pid = point_id(tn, idx)
                label = f"{meeting_dir.name}/{tn}#{idx}"
                if owner is not None:
                    copies[tn][meeting_dir.name].add(pid)
                    if meeting_dir.name == owner[0]:
                        owner_labels[pid] = label
                        owner_empty[pid] = not (c.get("content") or "").strip()
                if pid in where:
                    # 중복 원인을 확인할 수 있도록 이전 위치와 현재 위치를 함께 기록한다.
                    collide.append({"pid": pid, "tdoc": tn, "index": idx,
                                    "prev": where[pid], "cur": label,
                                    "prev_meeting": where[pid].split("/", 1)[0],
                                    "cur_meeting": meeting_dir.name})
                where[pid] = label
                if not (c.get("content") or "").strip():
                    empty.add(pid)
                else:
                    empty.discard(pid)
    excluded: set[int] = set()
    for number, meetings in copies.items():
        owner_meeting = DECLARED_OWNER[number][0]
        own = meetings.get(owner_meeting, set())
        for meeting, ids in meetings.items():
            if meeting != owner_meeting:
                excluded.update(ids - own)
    # 빈 본문 판정도 마지막 순회 사본이 아니라 선언된 회의를 따른다.
    where.update(owner_labels)
    for pid, is_empty in owner_empty.items():
        if is_empty:
            empty.add(pid)
        else:
            empty.discard(pid)
    if ownership is not None:
        ownership["excluded"] = excluded
    if not where and not unread:
        unread.append(f"검사할 파싱 청크가 없음: {wg_base}")
    return where, empty, unread, collide


def _chunk_body(wg_base: Path, meeting: str, tdoc: str, index) -> str | None:
    """회의·TDoc 번호·chunkIndex가 일치하는 본문을 반환한다. 못 찾으면 None.

    문서 폴더 이름과 tdocNumber가 다를 수 있어 예상 경로를 먼저 읽은 뒤,
    같은 회의의 다른 chunks.json에서 tdocNumber를 확인한다.
    """
    direct = wg_base / meeting / tdoc / "chunks.json"
    mdir = wg_base / meeting
    # 이름이 맞는 파일이 다른 tdocNumber를 담아도 메타데이터로 다시 찾는다.
    cands = [direct] if direct.is_file() else []
    if mdir.is_dir():
        cands.extend(path for path in sorted(mdir.glob("*/chunks.json")) if path != direct)
    for f in cands:
        try:
            o = _read_chunks(f)
        except (OSError, UnicodeError, ValueError):
            continue
        if o.get("tdocNumber", f.parent.name) != tdoc:
            continue
        for c in o.get("chunks", []):
            if c.get("chunkIndex", 0) == index:
                return c.get("content") or ""
    return None


def _sha(text: str | None) -> str | None:
    return None if text is None else hashlib.sha256(text.encode("utf-8")).hexdigest()


def classify_collisions(wg_base: Path, collisions: list[dict], client, coll: str,
                        *, ownership: dict | None = None) -> dict:
    """ID 중복을 문서 내 중복·회의 간 동일 본문·회의 간 본문 불일치로 나눈다.

    본문이 다른 사본은 컬렉션의 해당 ID를 조회하고, 적재 본문의 해시를 비교해
    선언된 회의의 본문이 적재되었는지 판정한다. 조회 실패는 별도 오류로 기록한다.
    """
    # 같은 순회에서 만든 ownership를 전달하면 트리를 다시 읽지 않는다.
    intra: list[dict] = []
    same_body: list[dict] = []
    divergent: list[dict] = []
    for c in collisions:
        if c["prev_meeting"] == c["cur_meeting"]:
            intra.append(c)
            continue
        a = _chunk_body(wg_base, c["prev_meeting"], c["tdoc"], c["index"])
        b = _chunk_body(wg_base, c["cur_meeting"], c["tdoc"], c["index"])
        if a is not None and a == b:
            same_body.append(c)
            continue
        c["sha"] = {c["prev_meeting"]: _sha(a), c["cur_meeting"]: _sha(b)}
        divergent.append(c)

    if ownership is None:
        ownership = {}
        scan_tree(wg_base, ownership=ownership)
    excluded = ownership["excluded"]
    for c in divergent:
        if c["pid"] in excluded:
            c.update(declared_excluded=True, holder=None, verdict=None)
            continue
        owner = DECLARED_OWNER.get(c["tdoc"])
        if owner is not None:
            body = _chunk_body(wg_base, owner[0], c["tdoc"], c["index"])
            if body is not None:
                c["sha"][owner[0]] = _sha(body)
                if not body.strip():
                    c.update(owner_empty=True, holder=None, verdict=None)
                    continue
        try:
            pts = _retry(lambda: client.retrieve(coll, ids=[c["pid"]], with_payload=["content"]))
        except RuntimeError as e:
            c["verdict"] = f"적재본을 읽지 못함 — {e}"
            continue
        if not pts:
            c["verdict"] = "겹친 자리에 적재본이 없음 — 결손과 함께 볼 것"
            continue
        loaded = _sha(pts[0].payload.get("content") or "")
        owner = DECLARED_OWNER.get(c["tdoc"])
        # 같은 본문인 여러 사본의 회의 출처는 본문 해시만으로 구분하지 않는다.
        holder = (owner[0] if owner is not None and c["sha"].get(owner[0]) == loaded
                  else next((m for m, h in c["sha"].items() if h == loaded), None))
        c["holder"] = holder
        if owner is None:
            c["verdict"] = "선언되지 않은 갈라짐 — 정당 소유 회의를 정해 DECLARED_OWNER 에 근거와 함께 적을 것"
        elif holder is None:
            c["verdict"] = f"적재 본문이 비교한 사본의 해시와 일치하지 않음 — 정당 소유 {owner[0]}"
        elif holder != owner[0]:
            c["verdict"] = f"오배치 사본이 실려 있음 — 실린 벌 {holder} · 정당 소유 {owner[0]}"
        else:
            c["verdict"] = None

    return {"intra": intra, "same_body": same_body, "divergent": divergent,
            "excluded": excluded}


def compare(where: dict, empty: set, have: set, excluded: set | None = None) -> dict:
    """파싱 트리와 컬렉션의 ID 집합을 대조해 불일치 종류별로 나눈다.

        고아 = 보유 − 트리 전체        결손 = 기대 − 보유
        빈 청크 적재 = 보유 ∩ 빈 청크
    """
    excluded = excluded or set()
    expected = set(where) - empty - excluded
    return {
        "tree_chunks": len(where), "tree_empty": len(empty),
        "expected": len(expected), "have": len(have),
        "orphan": len(have - set(where)),
        "missing": len(expected - have),
        "loaded_empty": len(have & empty),
        "declared_not_loaded": len(excluded),
        "chimera": len(have & excluded),
        "missing_where": [where[i] for i in sorted(expected - have)],
        "loaded_empty_where": [where[i] for i in sorted(have & empty)],
        "chimera_where": [where[i] for i in sorted(have & excluded)],
        # JSON 보고서에는 불일치 ID 전체를 기록한다. CLI 예시 목록만 일부 표시한다.
        # 큰 정수를 부동소수점으로 해석하는 JSON 소비자에서도 ID를 보존하도록 문자열로 쓴다.
        "orphan_ids": [str(i) for i in sorted(have - set(where))],
    }


def _retry(call, tries: int = 3):
    """끊긴 연결을 데이터로 읽지 않기 위한 최소한의 재시도."""
    for attempt in range(tries):
        try:
            return call()
        except Exception as e:
            if attempt == tries - 1:
                raise RuntimeError(str(e)) from e


def collection_ids(client, name: str) -> set[int]:
    """컬렉션의 모든 ID를 읽고 조회 전후 건수와 조회 중 중복을 검사한다.

    연결 오류는 같은 offset에서 재시도한다. 빈 중간 페이지에도 다음 offset이
    있으면 계속 조회하며, 조기 종료·중복 ID·offset 반복·건수 변경은 거절한다.
    """
    def exact_count() -> int:
        response = _retry(lambda: client.count(collection_name=name, exact=True))
        count = getattr(response, "count", None)
        if type(count) is not int or count < 0:
            raise RuntimeError(f"{name}: exact count는 0 이상의 정수여야 합니다")
        return count

    before = exact_count()
    have: set[int] = set()
    nxt = None
    seen_offsets = set()
    while True:
        try:
            pts, nxt2 = _retry(lambda: client.scroll(name, limit=10000, offset=nxt,
                                                     with_payload=False, with_vectors=False))
        except RuntimeError as e:
            raise RuntimeError(f"{name} 스크롤 실패(offset={nxt}): {e}") from e
        if not isinstance(pts, list):
            raise RuntimeError(f"{name}: 스크롤 points는 배열이어야 합니다")
        for point in pts:
            pid = getattr(point, "id", None)
            if type(pid) is not int or pid < 0:
                raise RuntimeError(f"{name}: TDoc point id는 0 이상의 정수여야 합니다")
            if pid in have:
                raise RuntimeError(f"{name}: 스크롤 point id 중복: {pid}")
            have.add(pid)
        if len(have) > before:
            raise RuntimeError(f"{name}: 조회 건수가 사전 exact count를 초과했습니다")
        if nxt2 is None:
            after = exact_count()
            if before != after or len(have) != before:
                raise RuntimeError(
                    f"{name}: 전체 조회 불완전 또는 조회 중 건수 변경: "
                    f"before={before}, read={len(have)}, after={after}"
                )
            return have
        if (type(nxt2) not in (int, str)
                or (isinstance(nxt2, int) and nxt2 < 0)
                or (isinstance(nxt2, str) and not nxt2.strip())):
            raise RuntimeError(f"{name}: 스크롤 offset 형식 오류")
        token = (type(nxt2).__name__, str(nxt2))
        if token in seen_offsets:
            raise RuntimeError(f"{name}: 스크롤 offset 반복: {nxt2}")
        seen_offsets.add(token)
        nxt = nxt2


def main() -> int:
    ap = argparse.ArgumentParser(description="파싱 트리 ↔ tdoc 컬렉션 신원 대조")
    ap.add_argument("--wg", action="append", choices=WGS, help="대상 WG (기본: 전부)")
    ap.add_argument("--json", help="어긋난 id 전수를 적을 파일")
    args = ap.parse_args()
    targets = args.wg or WGS

    from qdrant_client import QdrantClient
    client = QdrantClient(url=QDRANT_URL, timeout=900, check_compatibility=False)
    try:
        try:
            names = {c.name for c in _retry(lambda: client.get_collections()).collections}
        except RuntimeError as e:
            print(f"🔴 컬렉션 목록을 읽지 못했습니다 — {e}")
            return 1

        report: dict[str, dict] = {}
        bad = 0
        for wg in targets:
            coll = axis.qdrant_collection(wg, "tdoc_chunks")
            if coll not in names:
                print(f"🔴 {wg}: 컬렉션 {coll} 부재 — 대조 불가")
                bad += 1
                continue
            ownership = {}
            where, empty, unread, collide = scan_tree(PARSED_BASE / wg, ownership=ownership)
            try:
                have = collection_ids(client, coll)
            except RuntimeError as e:
                # 조회 실패를 0건으로 대체하지 않고 해당 WG의 검사를 실패 처리한다.
                print(f"🔴 {wg}: 컬렉션을 끝까지 읽지 못했습니다 — {e}")
                bad += 1
                continue
            cls = classify_collisions(PARSED_BASE / wg, collide, client, coll,
                                      ownership=ownership)
            r = compare(where, empty, have, cls["excluded"])
            r["unread"] = unread
            misplaced = [c for c in cls["divergent"] if c.get("verdict")]
            r["collision_intra"] = [f"{c['prev']} ↔ {c['cur']}" for c in cls["intra"]]
            r["collision_same_body"] = [f"{c['prev']} ↔ {c['cur']}" for c in cls["same_body"]]
            r["collision_divergent"] = [
                {"tdoc": c["tdoc"], "index": c["index"], "prev": c["prev"], "cur": c["cur"],
                 "holder": c.get("holder"), "owner_empty": c.get("owner_empty", False),
                 "declared_excluded": c.get("declared_excluded", False),
                 "verdict": c.get("verdict")} for c in cls["divergent"]]
            report[wg] = r
            wrong = (r["orphan"] or r["missing"] or r["loaded_empty"] or r["chimera"]
                     or unread or cls["intra"] or misplaced)
            mark = "🔴" if wrong else "✅"
            print(f"{mark} {wg}: 트리 청크 {r['tree_chunks']}(빈 {r['tree_empty']}) · "
                  f"기대 {r['expected']} · 보유 {r['have']} → 고아 {r['orphan']} · "
                  f"결손 {r['missing']} · 빈 청크 적재 {r['loaded_empty']}"
                  + (f" · 읽지 못함 {len(unread)}" if unread else "")
                  + (f" · 문서 내 chunkIndex 중복 {len(cls['intra'])}" if cls["intra"] else "")
                  + (f" · 오배치 사본 적재 {len(misplaced)}" if misplaced else "")
                  + (f" · 제외 대상 청크 적재 {r['chimera']}" if r["chimera"] else "")
                  + (f" · 선언상 미적재 {r['declared_not_loaded']}" if r["declared_not_loaded"] else ""))
            # 본문이 같은 상류 재사용은 막지 않는다. 그러나 세어서 알린다 — 세지 않으면
            # 이 부류가 언제 늘었는지 아무 데도 남지 않는다.
            if cls["same_body"]:
                print(f"     상류 번호 재사용(본문 동일, 검색 결과 불변) {len(cls['same_body'])}건")
            for c in cls["intra"][:5]:
                print(f"     문서 내 chunkIndex 중복: {c['prev']} ↔ {c['cur']}")
            for c in cls["divergent"]:
                v = c.get("verdict")
                print(f"     {'🔴' if v else '·'} 갈라지는 재사용 {c['tdoc']}#{c['index']}: "
                      f"{c['prev']} ↔ {c['cur']} → " + (v or (
                          "선언상 미적재 대상" if c.get("declared_excluded") else
                          "정당 소유 본문이 비어 있어 미적재 대상" if c.get("owner_empty")
                          else f"정당 소유 {c['holder']}의 본문과 일치")))
            for w in r["missing_where"][:5]:
                print(f"     결손 예: {w}")
            for w in r["loaded_empty_where"][:5]:
                print(f"     빈 청크 적재: {w}")
            for w in r["chimera_where"][:5]:
                print(f"     선언상 제외할 사본의 청크가 적재됨: {w}")
            if wrong:
                bad += 1

        if args.json:
            output = Path(args.json)
            output.parent.mkdir(parents=True, exist_ok=True)
            write_json_atomic(output, report)
            print(f"기록: {args.json}")

        if bad:
            print(f"🔴 {bad}개 WG 에서 트리와 컬렉션이 같은 집합을 가리키지 않습니다.")
            return 1
        print("✅ 모든 WG 에서 파싱 트리와 tdoc 컬렉션의 신원 집합이 일치")
        return 0
    except (OSError, UnicodeError, ValueError, RuntimeError) as exc:
        print(f"🔴 대조 또는 결과 저장 실패: {exc}")
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
