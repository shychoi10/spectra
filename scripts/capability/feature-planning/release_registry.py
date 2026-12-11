#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""식별자 이름의 release 표기와 인용 본문의 판본을 확인하는 등록부.

ASN.1 IE·단말 능력 이름에서 관측한 `-rNN` 접미사와 무접미 이름을 구분한다.
렌더러와 게이트는 같은 등록부를 사용해 항목의 release 선언을 대조한다.
특정 접미사를 명시한 이름은 그 값을, 무접미 가족 이름은 등록부에서 관측한
최소 접미사 값을 사용한다. 접미사 없는 이름도 관측됐으면 최소값을 확정하지 않는다.
이름의 표기와 실제 최초 도입 시점은 각각 확인한다.

컬렉션·필드·이름 형식·대소문자 규약은 layer_axis_map.yaml의
release_attribution.identifier_registry 선언을 따른다. EvidenceReleases는
실제 used 회수 기록·보관 본문·현재 점을 대조해 인용 본문의 판본을 확인한다.
## Changelog
- 1.3.1: 현행 판본 계약 확인. 이름의 release 표기와 무접미 이름의 관측을 구분하고,
  인용 본문의 판본은 실제 used 회수 기록·보관 본문·현재 원문 점의 결속으로 확인한다.
  이 항목은 현행 계약 요약이다.
"""
from __future__ import annotations

__version__ = "1.3.1"

import ast
import hashlib
import json
import re
import sys
import urllib.error
from functools import lru_cache
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common     # noqa: E402
import plan_doc   # noqa: E402
sys.path.insert(0, str(planning_common.PROJECT_ROOT / 'scripts/common/common'))
from capability_members import source_members


def declaration() -> dict:
    d = (plan_doc.axis_map().get("release_attribution") or {}).get("identifier_registry") or {}
    if not d.get("sources") or not d.get("suffix_form"):
        raise ValueError("축 지도 release_attribution.identifier_registry 미선언 — "
                         "식별자 release 를 코드가 대신 정하지 않는다")
    return d


def _field(payload: dict, path: str):
    """점으로 구분된 두 단계 필드를 읽고, 문자열로 저장된 사전은 literal_eval로 해석한다."""
    head, _, tail = str(path).partition(".")
    v = payload.get(head)
    if not tail:
        return v
    if isinstance(v, str):
        try:
            v = ast.literal_eval(v)
        except (ValueError, SyntaxError):
            return None
    return v.get(tail) if isinstance(v, dict) else None


@lru_cache(maxsize=1)
def index() -> dict:
    """bare 이름(선언된 대소문자 규약 적용) → {"releases": frozenset[int], "bare_seen": bool}.

    `bare_seen`은 접미사 없는 이름을 corpus에서 관측했다는 뜻이다.
    관측만으로 도입 시점을 정할 수 없으므로 최소 release 요구를 만들지 않는다.
    """
    d = declaration()
    suffix = re.compile(str(d["suffix_form"]))
    fold = str(d.get("match") or "").strip() == "case_insensitive"
    live = set(planning_common.live_collections())
    out: dict = {}
    for src in d["sources"]:
        coll = str(src.get("collection") or "")
        if coll not in live:
            continue
        field, form = str(src.get("name_field") or ""), str(src.get("name_form") or "")
        allform = str(src.get("names_form") or "")
        rx = re.compile(form) if form else None
        rx_all = re.compile(allform) if allform else None
        for pay in planning_common.qscroll_all(coll, [], page=512):
            raw = _field(pay, field)
            if field == 'capability.members':
                raw = list(source_members(pay))
            if not raw:
                continue
            # 배열의 각 항목을 개별 이름으로 해석한다. 배열 전체를 문자열로 바꾸면
            # 접미사가 없는 이름과 이웃 항목의 release 접미사를 구분할 수 없다.
            values = raw if isinstance(raw, list) else [raw]
            names = []
            for value in values:
                if rx_all is not None:
                    names.extend(str(x).strip() for x in rx_all.findall(str(value)))
                else:
                    m = rx.search(str(value)) if rx else None
                    names.append((m.group(1) if m else str(value)).strip())
            for name in names:
                if not name:
                    continue
                sm = suffix.search(name)
                bare = name[:sm.start()] if sm else name
                key = bare.lower() if fold else bare
                slot = out.setdefault(key, {"releases": set(), "bare_seen": False})
                if sm:
                    slot["releases"].add(int(sm.group(1)))
                else:
                    slot["bare_seen"] = True
    return {k: {"releases": frozenset(v["releases"]), "bare_seen": v["bare_seen"]}
            for k, v in out.items()}


def min_release(token: str):
    """식별자가 요구하는 최소 release. 모르면 None(판정하지 않는다)."""
    return verdict(token)["min_release"]


def verdict(token: str) -> dict:
    """이름의 관측 상태를 반환한다: verdict·min_release·releases·bare_seen.

    suffix_min_release는 이름에서 읽은 release 표기, bare_seen은 무접미 이름의
    관측, not_in_registry는 이름 목록의 부재다. 실제 최초 도입 시점은 별도 근거로
    확인한다. 반환 키는 기존 호출 계약을 유지한다.
    """
    d = declaration()
    fold = str(d.get("match") or "").strip() == "case_insensitive"
    suffix = re.compile(str(d["suffix_form"]))
    name = str(token or "").strip()
    sm = suffix.search(name)
    bare = name[:sm.start()] if sm else name
    slot = index().get(bare.lower() if fold else bare)
    if not slot:
        return {"verdict": "not_in_registry", "min_release": None,
                "releases": [], "bare_seen": False}
    rels = sorted(slot["releases"])
    if sm:
        return {"verdict": "suffix_min_release", "min_release": int(sm.group(1)),
                "releases": rels, "bare_seen": slot["bare_seen"]}
    if slot["bare_seen"]:
        return {"verdict": "bare_seen", "min_release": None,
                "releases": rels, "bare_seen": True}
    if not rels:
        return {"verdict": "not_in_registry", "min_release": None,
                "releases": [], "bare_seen": False}
    return {"verdict": "suffix_min_release", "min_release": rels[0],
            "releases": rels, "bare_seen": False}


def _optional_json_object(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        if path.is_symlink():
            raise
        return {}
    raw = json.loads(text)
    if not isinstance(raw, dict):
        raise ValueError(f"{path.name}의 최상위 값은 객체여야 함")
    return raw


def read_case_log(case_dir: Path) -> dict:
    """release 판정에 쓰는 회수 기록을 읽고 소비하는 필드의 형식을 검사한다."""
    raw = _optional_json_object(case_dir / "retrieval_log.json")
    if "case_id" in raw:
        planning_common.validate_case_id(raw["case_id"])
    if "evidence_bindings" in raw and not isinstance(raw["evidence_bindings"], dict):
        raise ValueError("retrieval_log.json의 evidence_bindings는 객체여야 함")
    axes = raw.get("axes", [])
    if not isinstance(axes, list) or any(not isinstance(axis, dict) for axis in axes):
        raise ValueError("retrieval_log.json의 axes는 객체 배열이어야 함")
    for axis in axes:
        probes = axis.get("probes", [])
        if not isinstance(probes, list) or any(not isinstance(probe, dict) for probe in probes):
            raise ValueError("retrieval_log.json의 probes는 객체 배열이어야 함")
        for probe in probes:
            hits = probe.get("hits", [])
            if not isinstance(hits, list) or any(not isinstance(hit, dict) for hit in hits):
                raise ValueError("retrieval_log.json의 hits는 객체 배열이어야 함")
            if any("chunkId" in hit and not isinstance(hit["chunkId"], str) for hit in hits):
                raise ValueError("retrieval_log.json의 chunkId는 문자열이어야 함")
    return raw


class EvidenceReleases:
    """used 조회 기록·보관 본문·현재 Qdrant 포인트를 대조해 절 본문의 release를 읽는다.

    이름에서 관측한 release 표기와 절 본문 판본은 서로 다른 증거다. 본문 판본은
    collection과 본문 SHA가 하나로 정해지고 현재 포인트와 본문 바이트가 같을 때만 읽는다.
    회수 실패·모호성·변조는 빈 release로 숨기지 않고 호출 게이트에 전달한다.
    """

    def __init__(self, log: dict, bodies: dict):
        self.log, self.bodies = log, bodies
        self.used: dict[str, set[str]] = {}
        self.cache: dict[str, set[int]] = {}
        self.errors: dict[str, str] = {}
        for axis in log.get("axes") or []:
            for probe in axis.get("probes") or []:
                for hit in probe.get("hits") or []:
                    if hit.get("disposition") == "used" and hit.get("chunkId"):
                        self.used.setdefault(hit["chunkId"], set()).add(
                            str(probe.get("collection") or ""))

    @classmethod
    def from_case(cls, case_dir: Path, *, log=None):
        log = read_case_log(case_dir) if log is None else log
        case_id = log.get("case_id", "")
        if not case_id:
            return cls(log, {})
        body_path = planning_common.log_dir_ro(case_id) / planning_common.BODIES_NAME
        raw = _optional_json_object(body_path)
        bodies = raw.get("bodies", raw)
        if not isinstance(bodies, dict):
            raise ValueError(f"{body_path.name}의 bodies는 객체여야 함")
        return cls(log, bodies)

    def get(self, cid: str) -> set[int]:
        if cid in self.cache:
            return self.cache[cid]
        self.cache[cid] = set()
        cols = self.used.get(cid)
        if not cols:
            return set()
        declaration = plan_doc.release_attribution().get("source_metadata") or {}
        if not declaration:
            return set()
        try:
            binding = (self.log.get("evidence_bindings") or {}).get(cid)
            if binding is not None:
                if (not isinstance(binding, dict)
                        or set(binding) != {"collection", "body_sha256"}
                        or binding.get("collection") not in cols
                        or not re.fullmatch(r"[0-9a-f]{64}", str(binding.get("body_sha256")))):
                    raise ValueError("collection·본문 SHA binding 형식/used 조회 기록 불일치")
                cols = {binding["collection"]}
            if len(cols) != 1 or "" in cols:
                raise ValueError("used 조회 기록의 컬렉션이 하나로 정해지지 않음")
            coll = next(iter(cols))
            # ASN.1 이름/능력의 release 표기는 이름 등록부에서 대조한다.
            if planning_common.contract_kind_for_collection(coll) not in declaration["kinds"]:
                return set()
            entries = [e for e in planning_common.body_entries(self.bodies.get(cid))
                       if planning_common.body_collection(e) == coll]
            held = {planning_common.body_text(e) for e in entries} - {""}
            if len(held) != 1:
                raise ValueError("used 컬렉션의 보관 본문이 하나로 정해지지 않음")
            body = next(iter(held))
            if binding and hashlib.sha256(body.encode("utf-8")).hexdigest() != binding["body_sha256"]:
                raise ValueError("binding과 보관 본문의 SHA256 불일치")
            points = planning_common.qscroll_all(
                coll, [{"key": declaration["id_field"], "match": {"value": cid}}])
            if len(points) != 1:
                raise ValueError("현재 원문 점이 정확히 하나가 아님")
            point = points[0]
            if planning_common.contract_kind_for_collection(coll) == 'capabilities' and not source_members(point):
                raise ValueError('capability source row/edition receipt does not bind')
            if (point.get(declaration["id_field"]) != cid
                    or point.get(declaration["current_field"]) is not True
                    or planning_common.body_of(point, coll,
                        planning_common.contract_kind_for_collection(coll)) != body):
                raise ValueError("현재 점의 식별자·최신 상태·본문 바이트 불일치")
            raw = point.get(declaration["release_field"])
            if not isinstance(raw, list) or not raw:
                raise ValueError("현재 점의 release metadata 부재/형식 오류")
            matches = [re.fullmatch(declaration["release_form"], x)
                       if isinstance(x, str) else None for x in raw]
            if not all(matches):
                raise ValueError("현재 점의 release 표기 형식 오류")
            self.cache[cid] = {int(m.group(1)) for m in matches}
        except (ValueError, KeyError, TypeError, OSError, urllib.error.URLError) as exc:
            self.errors[cid] = str(exc)
        return self.cache[cid]

    def cited(self, text: str) -> set[int]:
        return set().union(*(self.get(t.strip()) for t in plan_doc.INLINE_CODE_RE.findall(text)
                                if not plan_doc.releases_cited(f"`{t}`")))


def main() -> int:
    idx = index()
    with_suffix = [k for k, v in idx.items() if v["releases"] and not v["bare_seen"]]
    print(f"식별자 {len(idx)}종 · release 접미사만 가진 이름 {len(with_suffix)}종")
    for k in sorted(with_suffix)[:10]:
        print(f"  {k} → {sorted(idx[k]['releases'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
