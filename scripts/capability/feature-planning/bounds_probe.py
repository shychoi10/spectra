#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 5a — 제약 표의 식별자로 corpus를 다시 조회한다.

Spec: docs/capability/feature-planning/steps/step_5_synthesis.md
      docs/capability/feature-planning/steps/layer_axis_map.yaml §constraint_bounds
LLM 호출: 0 (Qdrant lexical 조회만)

산출: logs/capability/feature-planning/{case_id}/step5_bounds_probe.json

Step 1의 레이어별 검색과 별도로, 제약 표 항목에서 추출한 식별자 이름을 검색합니다.
`constraint_bounds.identifier_form`으로 식별자를 찾고, `range_declaration`에 정의된
형식으로 각 조회 본문에서 해당 식별자에 가장 가까운 값 범위 선언을 추출합니다.
범위 끝에 상수 이름이 있으면 상수 정의도 조회합니다.

조회 대상은 이 케이스의 `step1_layer_sweep.json`에 기록된 컬렉션의 합집합입니다.
조회 일부가 실패하면 오류를 기록하며, 이를 전체 corpus의 근거 부재로 해석하지 않습니다.
이 모듈은 조회 상태를 분류해 저장합니다. 발행 전 제약값 검사는 `synthesize.py`가 수행합니다.

`range_receipts`에는 값 범위 선언의 본문 구간·chunkId·컬렉션·목적지 메타데이터를
기록합니다. 같은 값 범위 표기(raw)와 컬렉션 조합에는 첫 출처 하나를 남깁니다.
조회한 청크와 범위의 표시 목록에는 상한이 있으며, 전체 관측 건수와 출처 기록은
별도 필드에 보존합니다.

## Changelog
- 1.5.0: 같은 컬렉션의 과거 content와 현재 text 본문을 함께 조회하고 실제 문자열 본문을
  점별로 읽는다. 필드별 AND를 OR로 묶어 같은 점을 중복 계수하지 않는다.
- 1.0.0: 신설.
- 1.1.0: 상수의 정의를 이름에 값이 매인 자리로만 본다. 종전에는 범위 선언 아무거나를 정의로
  세어, 그 상수를 범위의 끝으로 쓰기만 한 자리가 정의로 둔갑했다 — 코퍼스 밖 상수가
  회수된 값으로 뒤집혔다.
- 1.2.0: hit 을 표본이 아니라 전량 훑는다. 상한(32)을 두고 훑던 종전에는 이름이 많이
  등장할수록 선언 자리가 상한 밖으로 밀려나, hit 이 많은 이름일수록 "범위 없음" 이 되기
  쉬웠다 — 근거가 많을수록 부재 주장이 쉬워지는 거꾸로 된 방향이다.
- 1.3.0: 떠 온 값 범위 선언의 출처를 남긴다(`range_receipts` — chunkId · 파티션 · 본문에서
  떠낸 선언 문장). 종전에는 되짚기가 값을 corpus 에서 찾아 놓고 그 자리를 버렸으므로, 표의
  근거 칸은 축 스윕이 물어 온 chunk 만 인용할 수 있었다 — 값의 출처와 근거 칸의 출처가 다른
  채널이라 서로 맞을 이유가 없었다.
- 1.4.0: 출처 기록에 절 번호와 선언된 우선순위에 따른 목적지 값을 함께 기록한다. 절 번호를
  쓰지 않는 자리는 종전 표기로 되짚을 곳이 없었다.
"""
from __future__ import annotations

__version__ = "1.5.0"

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common
import plan_doc
from planning_common import PROJECT_ROOT, log_dir

SCHEMA_VERSION = "1.0"
OUT_NAME = "step5_bounds_probe.json"
SWEEP_NAME = "step1_layer_sweep.json"
SYNTHESIS_NAME = "synthesis.json"


def sweep_collections(case_id: str) -> list:
    """케이스의 Step 1 조회 기록에 선언된 컬렉션의 합집합을 반환한다."""
    p = log_dir(case_id) / SWEEP_NAME
    if not p.is_file():
        raise FileNotFoundError(f"{p} 부재 — 되짚을 조회 파티션을 이 파일에서 읽는다")
    d = json.loads(p.read_text(encoding="utf-8"))
    out = []
    for a in d.get("axes") or []:
        for pr in a.get("probes") or []:
            c = pr.get("collection")
            if c and c not in out:
                out.append(c)
    return sorted(out)


def _rel(p) -> str:
    """저장소 내부는 루트 기준 상대 경로로, 외부는 전달받은 경로로 표시한다."""
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def synthesis_path(case_id: str, case_dir=None) -> Path:
    """명시한 케이스 디렉토리를 우선 사용하고, 없으면 case_id로 경로를 찾는다.

    첫 실행에는 경로 탐색용 최종 조회 기록이 없을 수 있으므로 호출자가 이미 아는
    case_dir를 전달할 수 있다.
    """
    return Path(case_dir) if case_dir else planning_common.case_dir_for(case_id)


def bounds_rows(case_id: str, case_dir=None) -> list:
    """synthesis.json에서 제약 표의 축·항목·값·단위·인용 목록을 읽는다."""
    p = synthesis_path(case_id, case_dir) / SYNTHESIS_NAME
    if not p.is_file():
        return []
    doc = json.loads(p.read_text(encoding="utf-8"))
    out = []
    for aid, a in (doc.get("axes") or {}).items():
        for r in (a.get("bounds") or []):
            out.append({"axis_id": aid, "item": str(r.get("item") or ""),
                        "cells": {k: str(r.get(k) or "") for k in ("min", "max")},
                        "unit": str(r.get("unit") or ""),
                        "evidence": [str(c) for c in (r.get("evidence") or [])]})
    return out


def _receipt(ident: str, d: dict, body: str, cid: str, coll: str, pl: dict) -> dict:
    """값 범위 선언의 본문 구간과 chunkId·컬렉션·목적지 메타데이터를 반환한다.

    span은 d의 시작·끝 위치와 식별자 길이로 계산한 본문 슬라이스다. 목적지 종류와
    값은 plan_doc.destination_of가 선언된 우선순위에 따라 선택한다."""
    a = int(d.get("at") or 0)
    b = a + len(ident) + int(d.get("end") or 0)
    dkind, dval = plan_doc.destination_of(pl)
    return {"chunkId": cid, "collection": coll,
            "spec": str(pl.get("specNumber") or ""),
            "sectionNumber": str(pl.get("sectionNumber") or ""),
            "destinationKind": dkind, "destination": dval,
            "form": d["form"], "raw": d["raw"],
            "span": body[a:b].strip()}


def probe_identifier(ident: str, collections: list) -> dict:
    """주어진 컬렉션에서 식별자를 조회하고 본문에 연결된 값 범위를 수집한다.

    컬렉션 계약·본문 필드 확인 및 count 오류는 errors에 기록하고, scroll 오류는
    호출부로 전달한다. 조회 오류가 있으면 빈 ranges만으로 전체 부재를 확정할 수 없다.
    """
    if not collections:
        raise ValueError("제약값을 조회할 컬렉션 범위가 필요합니다")
    probes, ranges, chunk_ids = [], [], []
    receipts, seen_receipt = [], set()
    scanned = 0
    for coll in collections:
        kind = None
        try:
            kind = planning_common.contract_kind_for_collection(coll)
            if not kind:
                raise ValueError("컬렉션 조회 계약을 확인할 수 없습니다")
            must = planning_common.body_text_filter(coll, kind, [ident])
            if not must:
                raise ValueError("조회할 본문 필드를 확인할 수 없습니다")
            n = planning_common.qcount(coll, must)
        except Exception as e:                                   # 접속 실패와 0건은 다르다
            probes.append({"kind": kind, "lexical_class": "anchor_identifier",
                           "query": ident, "collection": coll, "hits": None,
                           "method": "MatchText", "error": f"{type(e).__name__}: {e}"})
            continue
        rec = {"kind": kind, "lexical_class": "anchor_identifier", "query": ident,
               "collection": coll, "hits": n, "method": "MatchText"}
        probes.append(rec)
        if not n:
            continue
        for pl in planning_common.qscroll_all(coll, must):
            scanned += 1
            cid = str(pl.get("chunkId") or "")
            body = planning_common.body_of(pl, coll, kind)
            if cid and cid not in chunk_ids:
                chunk_ids.append(cid)
            d = plan_doc.attached_range(ident, body)
            if d:
                ranges.append({"form": d["form"], "raw": d["raw"], "ends": d["ends"],
                               "symbolic": d["symbolic"], "distance": d["distance"],
                               "chunk_id": cid, "collection": coll})
                key = (d["raw"], coll)
                if cid and key not in seen_receipt:
                    seen_receipt.add(key)
                    receipts.append(_receipt(ident, d, body, cid, coll, pl))
    return {"probes": probes, "ranges": ranges, "chunk_ids": chunk_ids,
            "range_receipts": receipts, "scanned": scanned,
            "hits_total": sum(p["hits"] or 0 for p in probes),
            "errors": [p for p in probes if p.get("error")]}


def resolve_symbol(sym: str, collections: list, cache: dict) -> dict:
    """상수 정의와 조회 오류를 반환하고 상수 이름으로 결과를 캐시한다.

    cache는 같은 컬렉션·정의 형식 집합을 조회할 때만 공유한다. 정의로 인정할 형식은
    constant_definition_forms에서 읽으며 범위 끝의 상수 참조와 구분한다.
    resolved=False라도 조회 오류가 있으면 정의 부재로 확정할 수 없다.
    """
    if sym in cache:
        return cache[sym]
    forms = set(plan_doc.constant_definition_forms())
    rec = probe_identifier(sym, collections)
    resolved = [r for r in rec["ranges"] if r["form"] in forms]
    cache[sym] = {"symbol": sym, "hits_total": rec["hits_total"],
                  "definition_forms": sorted(forms),
                  "resolved": bool(resolved), "definitions": resolved[:4],
                  "receipts": [r for r in rec["range_receipts"] if r["form"] in forms],
                  "scanned": rec["scanned"],
                  "errors": rec["errors"]}
    return cache[sym]


def verdict_for(rec: dict, symbols: list) -> str:
    """오류·조회 건수·범위·상수 정의에 따라 다섯 조회 상태 중 하나를 반환한다."""
    if rec["errors"] or any(s.get("errors") for s in symbols):
        return "probe_error"
    if not rec["hits_total"]:
        return "absent"
    if not rec["ranges"]:
        return "no_range"
    if any(not r["symbolic"] for r in rec["ranges"]):
        return "range_found"
    if symbols and all(not s["resolved"] for s in symbols):
        return "range_symbolic_out_of_corpus"
    return "range_found"


def run(case_id: str, case_dir=None) -> dict:
    colls = sweep_collections(case_id)
    rows = bounds_rows(case_id, case_dir)
    idents: dict = {}
    for r in rows:
        ids = plan_doc.bounds_identifiers(r["item"])
        r["identifiers"] = ids
        for i in ids:
            idents.setdefault(i, []).append(r["axis_id"])

    cache: dict = {}
    out_ids = []
    for ident, axes in idents.items():
        rec = probe_identifier(ident, colls)
        syms = sorted({s for r in rec["ranges"] for s in r["symbolic"]})
        sym_recs = [resolve_symbol(s, colls, cache) for s in syms]
        out_ids.append({
            "identifier": ident,
            "axis_ids": sorted(set(axes)),
            "hits_total": rec["hits_total"],
            "scanned": rec["scanned"],
            "chunk_ids": rec["chunk_ids"][:8],
            "ranges": rec["ranges"][:8],
            "range_count": len(rec["ranges"]),
            "range_receipts": rec["range_receipts"],
            "symbols": sym_recs,
            "errors": rec["errors"] + [e for s in sym_recs for e in s.get("errors", [])],
            "verdict": verdict_for(rec, sym_recs),
            "probes": rec["probes"],
        })
    out_ids.sort(key=lambda d: d["identifier"].lower())

    dom = (plan_doc.constraint_bounds().get("table") or {}).get("cell_domain") or {}
    nr = str(dom.get("not_recovered") or "")
    by_id = {d["identifier"]: d for d in out_ids}
    row_out = []
    for r in rows:
        claims = [k for k, v in r["cells"].items() if v == nr]
        vs = [by_id[i]["verdict"] for i in r["identifiers"] if i in by_id]
        row_out.append({"axis_id": r["axis_id"], "item": r["item"],
                        "identifiers": r["identifiers"], "cells": r["cells"],
                        "unit": r["unit"], "evidence": r["evidence"],
                        "claims_not_recovered": claims, "identifier_verdicts": vs})

    tally: dict = {}
    for d in out_ids:
        tally[d["verdict"]] = tally.get(d["verdict"], 0) + 1
    return {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "collections": colls,
        "collections_source": f"logs/capability/feature-planning/{case_id}/{SWEEP_NAME} "
                              "axes[].probes[].collection 합집합",
        "identifier_source": "%s axes[].bounds[].item — "
                             "축 지도 constraint_bounds.identifier_form 이 지목한 자리"
                             % _rel(synthesis_path(case_id, case_dir) / SYNTHESIS_NAME),
        "scan": "hit 전량 (표본 상한 없음) — 부재 판정의 전제",
        "rows": row_out,
        "identifiers": out_ids,
        "totals": {"rows": len(row_out), "identifiers": len(out_ids),
                   "rows_without_identifier": sum(1 for r in row_out if not r["identifiers"]),
                   "verdicts": tally,
                   "probe_errors": sum(bool(p.get("error")) for d in out_ids for p in d["probes"])
                                   + sum(len(s["errors"]) for s in cache.values())},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case-id", required=True)
    ap.add_argument("--case-dir", default="", help="케이스 디렉토리 (기본: 이름으로 되짚기)")
    args = ap.parse_args()
    src = synthesis_path(args.case_id, args.case_dir or None) / SYNTHESIS_NAME
    if not src.is_file():
        print(f"[FAIL] 제약 표를 읽을 자리가 없다 — {src}\n"
              f"       0행은 '제약이 없다' 가 아니라 '읽을 자리를 못 찾았다' 이므로 "
              f"여기서 멈춘다. --case-dir 로 자리를 지목하라.", file=sys.stderr)
        return 1
    rec = run(args.case_id, args.case_dir or None)
    out = log_dir(args.case_id) / OUT_NAME
    planning_common.write_json(out, rec)
    t = rec["totals"]
    print(f"파티션      : {len(rec['collections'])}개 {rec['collections'][:4]} …")
    print(f"제약 행     : {t['rows']}행 (식별자 없는 행 {t['rows_without_identifier']})")
    print(f"식별자      : {t['identifiers']}개  판정 {t['verdicts']}")
    print(f"조회 오류   : {t['probe_errors']}건")
    print(f"-> {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
