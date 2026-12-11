#!/usr/bin/env python3
"""근거 spec과 주체의 축 선언을 대조해 서술 행의 레이어 위치를 조정한다.

현재 축이 인용 chunkId의 spec과 대응하는지, 행위 주체가 그 축을 담당할 수 있는지
확인한다. 조건에 맞지 않는 행은 근거 chunkId가 가장 많이 대응하는 적법 축으로 옮긴다.
동률이면 축 지도 선언 순서를 사용한다. spec은 회수 hit의 필드에서 읽는다."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import planning_common          # noqa: E402
import plan_doc        # noqa: E402

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

ROW_KINDS = ("actions", "bounds", "completion")


def chunk_specs(log: dict) -> dict:
    """전체 축의 회수 hit에서 chunkId별 spec 대응을 수집한다."""
    out: dict = {}
    for a in log.get("axes") or []:
        for p in a.get("probes") or []:
            for h in p.get("hits") or []:
                cid, sp = str(h.get("chunkId") or "").strip(), str(h.get("spec") or "").strip()
                if cid and sp:
                    out.setdefault(cid, set()).add(sp)
    return out


def spec_axes() -> dict:
    """spec → 그 spec 을 대상으로 선언한 축. 선언에서만 읽는다."""
    out: dict = {}
    for aid in planning_common.axis_ids():
        for s in (planning_common.axis(aid) or {}).get("specs") or []:
            out.setdefault(str(s), []).append(aid)
    return out


def actor_axes(surface: str) -> list:
    """그 주체가 맡을 수 있는 축. `*` 는 제한 없음."""
    a = (plan_doc.normative_actors() or {}).get(surface) or {}
    return [str(x) for x in (a.get("axes") or [])]


def row_owner_counts(row: dict, cmap: dict, smap: dict) -> Counter:
    c: Counter = Counter()
    for cid in row.get("evidence") or []:
        for sp in cmap.get(str(cid)) or ():
            for aid in smap.get(sp) or ():
                c[aid] += 1
    return c


def seat_key(kind: str, row: dict):
    """완료 판정 행의 reading·outcome·anchor·evidence로 중복 비교 키를 만든다.

    anchor는 lane과 steps를 포함하고 evidence는 정렬한다.
    행위·제약 행은 이 중복 비교를 적용하지 않으므로 None을 반환한다."""
    if kind != "completion":
        return None
    anchor = row.get("anchor") or None
    a = (str(anchor.get("lane")), tuple(anchor.get("steps") or ())) if isinstance(anchor, dict) else None
    return (str(row.get("reading") or ""), str(row.get("outcome") or ""), a,
            tuple(sorted(str(x) for x in (row.get("evidence") or []))))


def admissible(aid: str, row: dict, counts: Counter) -> bool:
    if counts.get(aid, 0) <= 0:
        return False
    surface = str(row.get("actor") or "").strip()
    if not surface:
        return True
    allowed = actor_axes(surface)
    return not allowed or "*" in allowed or aid in allowed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case-dir", required=True)
    ap.add_argument("--apply", action="store_true", help="옮긴 결과를 synthesis.json 에 쓴다")
    args = ap.parse_args()

    case = Path(args.case_dir)
    syn = json.loads((case / "synthesis.json").read_text(encoding="utf-8"))
    log = json.loads((case / "retrieval_log.json").read_text(encoding="utf-8"))
    cmap, smap, order = chunk_specs(log), spec_axes(), list(planning_common.axis_ids())

    moves, stuck = [], []
    for aid in order:
        ent = (syn.get("axes") or {}).get(aid) or {}
        for kind in ROW_KINDS:
            keep = []
            for row in ent.get(kind) or []:
                counts = row_owner_counts(row, cmap, smap)
                if admissible(aid, row, counts):
                    keep.append(row)
                    continue
                cand = [x for x in order if x != aid and admissible(x, row, counts)]
                if not cand:
                    keep.append(row)
                    stuck.append((aid, kind, row))
                    continue
                top = max(counts[x] for x in cand)
                dst = next(x for x in cand if counts[x] == top)
                moves.append((aid, dst, kind, row))
            ent[kind] = keep

    merged = []
    for src, dst, kind, row in moves:
        bucket = syn["axes"].setdefault(dst, {}).setdefault(kind, [])
        key = seat_key(kind, row)
        if key is not None and any(seat_key(kind, r) == key for r in bucket):
            # 대상 축에 같은 완료 판정 키의 행이 있으면 기존 행을 유지한다.
            # 이동할 행은 중복 목록에 기록하고 대상 축에 다시 추가하지 않는다.
            merged.append((src, dst, kind, row))
            continue
        bucket.append(row)

    tally: Counter = Counter(f"{s} → {d} ({k})" for s, d, k, _ in moves)
    for k, n in tally.most_common():
        print(f"  {k}: {n}건")
    print(f"[요약] 재배치 대상 행 {len(moves)}건 "
          f"(대상 축의 기존 행과 중복되어 제외할 행 {len(merged)}건 포함) · "
          f"이동할 수 있는 축이 없는 행 {len(stuck)}건")
    for src, dst, kind, row in merged:
        print(f"  [중복 제외 대상] {src} → {dst}/{kind}: "
              f"{str(row.get('reading') or '')}·{str(row.get('outcome') or '')} "
              f"근거 {row.get('evidence')}")
    for aid, kind, row in stuck[:5]:
        what = str(row.get("text") or row.get("item") or row.get("observation") or "")[:60]
        print(f"  [이동할 축 없음] {aid}/{kind}: {what}… 근거 {row.get('evidence')}")
    if args.apply and moves:
        planning_common.write_json(case / "synthesis.json", syn)
        print("synthesis.json 갱신 — 재렌더 필요")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
