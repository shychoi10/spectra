"""이메일 E-4의 release 변형 간 벡터 변화량(TDS) 공통 계산.

Spec: 각 WG phase-4/design-spec/anchor_health_spec.md §7.
Ontology: Section의 release·chunkIndex 및 candidate section ANCHORS.
Cycle: 저장 벡터 조회, 입력·계약수 검사, 인접 release 쌍 계산, 읽기 전용 앵커 대조.
배경: WG별 비준 계약과 연결 대상을 유지하고 같은 계산·입력 검사를 공유한다.
사용: 각 WG phase-4/neo4j/02_tds_release_drift.py에서 호출한다.
LLM 호출: 없음. 기존 벡터와 읽기 전용 DB 세션을 사용한다.
"""
from __future__ import annotations

import json
import math
import re
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from neo4j import READ_ACCESS


@dataclass(frozen=True)
class TdsSettings:
    """WG가 선택한 컬렉션·비준 기대수·출력 정보."""

    root: Path
    collection: str
    output: Path
    uri: str
    auth: Any
    expected_points: int
    expected_groups: int
    expected_multi_groups: int
    expected_all_pairs: int
    script: str
    version: str


@dataclass(frozen=True)
class TdsServices:
    """현재 WG의 조회·계산·저장 함수를 명시적으로 전달한다."""

    scroll: Callable
    group: Callable
    cosine_distance: Callable
    percentile: Callable
    canonical_sid: Callable
    open_driver: Callable
    publish: Callable


_REL_RE = re.compile(r"^Rel-(\d+)$")
# Neo4j release-키 sectionId → release-무관 정규형 (예: 38.201-Rel-15-4.1.1 → 38.201-4.1.1)
_SID_RELKEY_RE = re.compile(r"^(.+?)-Rel-\d+-(.+)$")

CY_ANCHORED_SECTIONS = """
MATCH ()-[a:ANCHORS]->(t:Section)
WHERE a.state = 'candidate' AND a.channel = 'section'
RETURN DISTINCT t.sectionId AS sid
"""


def scroll_points(qdrant: str, collection: str, *, with_vector: bool = True, urlopen):
    """전량 scroll (payload + 저장 벡터). 신규 임베딩 없음 — 기저장분 재사용만.

    `with_vector=False` 는 계수만 필요한 재측정(--ratify-tds)용이다 — 그룹 구조는 payload 만으로 정해진다.
    """
    pts, offset, seen_offsets = [], None, set()
    while True:
        body = {"limit": 256, "with_vector": with_vector,
                "with_payload": {"include": ["specNumber", "sectionNumber",
                                             "chunkIndex", "isLatest",
                                             "specReleases", "sectionId",
                                             "_v2Split"]}}
        if offset is not None:
            body["offset"] = offset
        req = urllib.request.Request(
            f"{qdrant}/collections/{collection}/points/scroll",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=60) as r:
            res = json.load(r)["result"]
        pts.extend(res["points"])
        offset = res.get("next_page_offset")
        if offset is None:
            return pts
        if offset in seen_offsets:
            raise ValueError(f"Qdrant scroll offset 중복: {offset!r}")
        seen_offsets.add(offset)


def rel_span(spec_releases):
    """specReleases → (min, max) release 숫자. 빈/None 은 호출부에서 이미 release-무태그로
    제외하므로 여기 도달 시 비어 있음은 계약 위반(방어적 abort). 형식 비인식도 abort."""
    nums = []
    if not isinstance(spec_releases, list):
        raise ValueError("specReleases 는 release 문자열 목록이어야 함")
    for x in spec_releases:
        m = _REL_RE.fullmatch(x) if isinstance(x, str) else None
        if not m:
            sys.exit(f"[ABORT] specReleases 형식 비인식: {spec_releases}")
        nums.append(int(m.group(1)))
    if not nums:
        sys.exit(f"[ABORT] specReleases 비어 있음: {spec_releases}")
    return min(nums), max(nums)


def one_minus_cos(u, v):
    if (not isinstance(u, (list, tuple)) or not isinstance(v, (list, tuple))
            or not u or len(u) != len(v)):
        sys.exit("[ABORT] 저장 벡터 차원 불일치 또는 빈 벡터")
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in (*u, *v)):
        sys.exit("[ABORT] 저장 벡터에 유한 숫자가 아닌 값 발견")
    dot = sum(a * b for a, b in zip(u, v))
    nu = math.sqrt(sum(a * a for a in u))
    nv = math.sqrt(sum(b * b for b in v))
    if nu == 0.0 or nv == 0.0:
        sys.exit("[ABORT] 영벡터 발견 — 저장 벡터 이상")
    if not all(math.isfinite(x) for x in (dot, nu, nv, nu * nv)):
        sys.exit("[ABORT] 저장 벡터 코사인 계산 범위 초과")
    return 1.0 - dot / (nu * nv)


def nearest_rank(sorted_vals, p):
    """분위수 = nearest-rank(ceil(p·n)) 결정론 규칙 (보간 없음)."""
    k = max(1, math.ceil(p * len(sorted_vals)))
    return sorted_vals[k - 1]


def canonical_sid(sid: str):
    """release-키 sectionId 를 release-무관 정규형으로. 이미 정규형이면 그대로."""
    if not isinstance(sid, str) or not sid.strip():
        raise ValueError("Section.sectionId 가 비어 있거나 문자열이 아님")
    m = _SID_RELKEY_RE.match(sid)
    return (f"{m.group(1)}-{m.group(2)}", True) if m else (sid, False)


def group_points(pts):
    """(spec, 절, chunkIndex) 그룹화 — 본 실행 [2] 와 재측정이 같은 규칙을 쓰도록 한 자리에 둔다.

    release-무태그 포인트(specReleases 부재)는 release-순 정렬 대상이 아니므로 drift 그룹에서 제외하고
    별도 목록으로 돌려준다(은폐 없이 출력·로그 기록). 벡터 없이 scroll 한 point 는 vector=None 이다.
    """
    groups = {}
    release_exempt = []
    seen_ids = set()
    for p in pts:
        point_id = p.get("id")
        if (type(point_id) not in (str, int) or point_id == "" or
                point_id in seen_ids):
            raise ValueError(f"포인트 ID 누락·중복·타입 오류: {point_id!r}")
        seen_ids.add(point_id)
        pl = p["payload"]
        for name in ("specNumber", "sectionNumber", "sectionId"):
            if not isinstance(pl.get(name), str) or not pl[name].strip():
                raise ValueError(f"포인트 {point_id!r}: {name} 문자열 누락")
        if type(pl.get("chunkIndex")) is not int:
            raise ValueError(f"포인트 {point_id!r}: chunkIndex 정수 타입 오류")
        if "_v2Split" in pl and type(pl["_v2Split"]) is not bool:
            raise ValueError(f"포인트 {point_id!r}: _v2Split boolean 타입 오류")
        releases = pl.get("specReleases")
        if releases is not None and not isinstance(releases, list):
            raise ValueError(f"포인트 {point_id!r}: specReleases 목록 타입 오류")
        if not pl.get("specReleases"):
            release_exempt.append(
                {"point_id": p["id"], "specNumber": pl.get("specNumber"),
                 "sectionId": pl.get("sectionId")})
            continue
        key = (pl["specNumber"], pl["sectionNumber"], pl["chunkIndex"])
        variants = groups.setdefault(key, [])
        if variants and variants[0]["sectionId"] != pl["sectionId"]:
            raise ValueError(f"동일 절 그룹의 sectionId 불일치: {key!r}")
        variants.append(
            {"sectionId": pl["sectionId"], "isLatest": pl.get("isLatest"),
             "span": rel_span(pl.get("specReleases")),
             "releases": pl.get("specReleases"), "vector": p.get("vector"),
             "point_id": p["id"], "v2split": pl.get("_v2Split", False)})
    return groups, release_exempt


def measure_tds(collection: str, *, scroll, group):
    """tds 절을 벡터 없는 읽기 전용 scroll 로 다시 잰다(계약 대조 없음 — 재비준용 측정)."""
    pts = scroll(with_vector=False)
    groups, release_exempt = group(pts)
    multi = {k: v for k, v in groups.items() if len(v) >= 2}
    value = {"points": len(pts), "groups": len(groups), "multi_groups": len(multi),
             "all_pairs": sum(len(v) * (len(v) - 1) // 2 for v in multi.values())}
    measure = {"collection": collection, "release_exempt_points": len(release_exempt)}
    return value, measure


def build_tds(settings: TdsSettings, services: TdsServices):
    """검사한 release 쌍과 앵커 교집합을 계산하고 완결된 결과만 저장한다."""
    _ROOT, STATS_PATH, COLLECTION = settings.root, settings.output, settings.collection
    NEO4J_URI, NEO4J_AUTH = settings.uri, settings.auth
    EXPECTED_POINTS, EXPECTED_GROUPS = settings.expected_points, settings.expected_groups
    EXPECTED_MULTI_GROUPS, EXPECTED_ALL_PAIRS = settings.expected_multi_groups, settings.expected_all_pairs
    scroll_all_points, group_points = services.scroll, services.group
    one_minus_cos, nearest_rank = services.cosine_distance, services.percentile
    canonical_sid = services.canonical_sid
    # [1] 저장 벡터 전량 확보 + Spec §7 계약치 대조
    pts = scroll_all_points()
    print(f"[1] scroll: {len(pts)} points (저장 벡터 재사용, 신규 임베딩 0)")
    if len(pts) != EXPECTED_POINTS:
        sys.exit(f"[ABORT] point 수 불일치: {len(pts)} vs Spec §7 {EXPECTED_POINTS}")

    # [2] (spec, 절, chunkIndex) 그룹화 + S0 교차검증
    #     release-무태그 포인트(specReleases 부재)는 release-순 정렬 대상이 아니므로 drift
    #     그룹에서 제외하고 별도 집계(은폐 없이 출력·로그 기록). formal Spec 노드에 release
    #     링크가 없는 경우의 충실한 반영이며 전 WG 공통 규칙(해당 포인트 없으면 0 — no-op).
    groups, release_exempt = group_points(pts)
    exempt_specs = sorted({r["specNumber"] for r in release_exempt})
    multi = {k: v for k, v in groups.items() if len(v) >= 2}
    all_pairs = sum(len(v) * (len(v) - 1) // 2 for v in multi.values())
    print(f"[2] 그룹 {len(groups)} · 다중-변형 {len(multi)} · 전체 쌍 C(n,2) {all_pairs}"
          f" · release-무태그 제외 {len(release_exempt)} {exempt_specs}")
    if (len(groups) != EXPECTED_GROUPS or len(multi) != EXPECTED_MULTI_GROUPS
            or all_pairs != EXPECTED_ALL_PAIRS):
        sys.exit(f"[ABORT] 그룹 구조 불일치: groups={len(groups)}/{EXPECTED_GROUPS} "
                 f"multi={len(multi)}/{EXPECTED_MULTI_GROUPS} "
                 f"pairs={all_pairs}/{EXPECTED_ALL_PAIRS}")

    # [3] release 순 정렬 + 쌍 분류(well-defined / excluded) + 인접 쌍 1−cos (Spec §7-1)
    #     제외 기준(§7-1 "release 변형 간 쌍" 전제 미충족 — 원값은 전량 기록):
    #       span-duplicated-endpoint = 그룹 내 동일 release-span 변형 ≥2 (대표 비유일)
    #       v2split-endpoint = 재분할 하위 청크 (chunkIndex 로컬 재부여 → release 간 비정렬)
    #       non-disjoint-spans = 인접 두 변형의 span 겹침 (release 선후 미정의)
    group_records, all_tds, overlap_detail = [], [], []
    excluded_pairs_total, reason_counts = 0, {}
    for key, variants in sorted(multi.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2])):
        variants.sort(key=lambda x: (x["span"][0], x["span"][1], str(x["point_id"])))
        span_counts = {}
        for v in variants:
            span_counts[v["span"]] = span_counts.get(v["span"], 0) + 1
        dup_spans = {s for s, c in span_counts.items() if c >= 2}
        if dup_spans or any(a["span"] != b["span"] and a["span"][1] >= b["span"][0]
                            for a, b in zip(variants, variants[1:])):
            overlap_detail.append(
                {"group": list(key),
                 "variants": [{"point_id": v["point_id"], "releases": v["releases"],
                               "v2split": v["v2split"]} for v in variants]})
        pair_vals, pairs = [], []
        for a, b in zip(variants, variants[1:]):
            tds = one_minus_cos(a["vector"], b["vector"])
            reasons = []
            if a["span"] in dup_spans or b["span"] in dup_spans:
                reasons.append("span-duplicated-endpoint")
            if a["v2split"] or b["v2split"]:
                reasons.append("v2split-endpoint")
            if a["span"] != b["span"] and a["span"][1] >= b["span"][0]:
                reasons.append("non-disjoint-spans")
            pair = {"from_releases": a["releases"], "to_releases": b["releases"],
                    "from_point": a["point_id"], "to_point": b["point_id"],
                    "tds": round(tds, 6)}
            if reasons:
                pair["excluded_reasons"] = reasons
                excluded_pairs_total += 1
                for r0 in reasons:
                    reason_counts[r0] = reason_counts.get(r0, 0) + 1
            else:
                pair_vals.append(tds)
            pairs.append(pair)
        all_tds.extend(pair_vals)
        rec = {"group": list(key), "sectionId": variants[0]["sectionId"],
               "n_variants": len(variants), "pairs": pairs,
               "n_pairs_tds_basis": len(pair_vals)}
        if len(pair_vals) >= 2:
            rec["tds_mean"] = round(sum(pair_vals) / len(pair_vals), 6)
        group_records.append(rec)
    n_adjacent = sum(len(r["pairs"]) for r in group_records)
    n_basis = len(all_tds)
    print(f"[3] 인접 쌍 {n_adjacent} = TDS 기저(well-defined) {n_basis} "
          f"+ 제외 {excluded_pairs_total} (사유별 {reason_counts}) "
          f"· span 중복/겹침 그룹 {len(overlap_detail)}")

    # [4] 분포 요약 (θ_drift 도출 원료 — Spec §3-3; 판정·상태 쓰기 없음)
    #     기저 = well-defined 쌍만 (제외 쌍 원값은 groups[].pairs 에 전량 보존)
    sv = sorted(all_tds)
    if not sv:
        sys.exit("[ABORT] TDS 기저가 비어 있음 — release 간 유효 쌍이 필요합니다")
    dist = {"n": n_basis, "min": round(sv[0], 6), "max": round(sv[-1], 6),
            "mean": round(sum(sv) / len(sv), 6),
            "percentile_method": "nearest-rank ceil(p*n), 보간 없음",
            **{f"p{int(p * 100)}": round(nearest_rank(sv, p), 6)
               for p in (0.25, 0.50, 0.75, 0.90, 0.95, 0.99)}}
    print(f"[4] TDS 분포(well-defined 기저): n={dist['n']} min={dist['min']} "
          f"p50={dist['p50']} p90={dist['p90']} max={dist['max']}")

    # [5] anchored 교집합 (Spec §7-3): section 채널 candidate 절 ∩ 다중-변형 그룹
    driver = services.open_driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        with driver.session(default_access_mode=READ_ACCESS) as sess:
            anchored_raw = [r["sid"] for r in sess.run(CY_ANCHORED_SECTIONS)]
    finally:
        driver.close()
    anchored_canon, n_relkey = set(), 0
    for sid in anchored_raw:
        canon, was_relkey = canonical_sid(sid)
        n_relkey += int(was_relkey)
        anchored_canon.add(canon)
    multi_sids = {}
    for rec in group_records:
        multi_sids.setdefault(rec["sectionId"], []).append(rec)
    inter = sorted(anchored_canon & set(multi_sids))
    inter_detail = [
        {"sectionId": sid,
         "groups": [{"group": r["group"], "n_variants": r["n_variants"],
                     "pair_tds": [p["tds"] for p in r["pairs"]
                                  if "excluded_reasons" not in p],
                     "n_pairs_excluded": len(r["pairs"]) - r["n_pairs_tds_basis"]}
                    for r in multi_sids[sid]]}
        for sid in inter]
    print(f"[5] anchored 교집합: candidate 절 {len(anchored_raw)} "
          f"(release-키 형식 {n_relkey}) → 정규형 {len(anchored_canon)} · "
          f"다중-변형 sectionId {len(multi_sids)} · 교집합 {len(inter)}")

    # [6] 산출 저장 (읽기 전용 스크립트 — KG/VDB 부작용 0)
    stats = {
        "script": settings.script, "version": settings.version,
        "collection": COLLECTION, "points_scrolled": len(pts),
        "release_exempt_points": len(release_exempt),
        "release_exempt_specs": exempt_specs,
        "release_exempt_detail": release_exempt,
        "groups_total": len(groups), "groups_multi_variant": len(multi),
        "pairs_all_c_n_2": all_pairs, "pairs_adjacent": n_adjacent,
        "pairs_tds_basis": n_basis, "pairs_excluded": excluded_pairs_total,
        "excluded_reason_counts": reason_counts,
        "pair_count_note": ("Spec §7 실측 행의 쌍 수는 S0 의 전체 쌍 C(n,2) 합계(pairs_all_c_n_2)이고 "
                            "§7-1 정의(release 순 인접 쌍)의 실측은 pairs_adjacent — "
                            "두 수치를 병기해 계보를 보존. TDS 분포 기저는 그중 "
                            "well-defined 쌍만(제외 사유·원값은 groups[].pairs 전량 기록)"),
        "span_overlap_groups": [d["group"] for d in overlap_detail],
        "anomalous_span_duplication": {
            "groups": overlap_detail,
            "collection_v2split_points": sum(
                1 for p in pts if p["payload"].get("_v2Split")),
            "root_cause": ("이 실행은 _v2Split 표시와 동일·겹침 release-span을 기록한다. "
                           "포인트 본문을 조회하지 않으므로 내용의 동일 여부나 중복 적재 원인은 "
                           "판정하지 않는다. 실제 원인은 원본 청크와 적재 이력을 대조해 확인한다. "
                           "E-4에서는 D VDB를 수정하지 않고 관측값을 기록한다(Spec §10)."),
        },
        "tds_distribution": dist,
        "anchored_intersection": {
            "anchored_candidate_section_sids_raw": len(anchored_raw),
            "anchored_relkey_format": n_relkey,
            "anchored_canonical_distinct": len(anchored_canon),
            "multi_variant_section_ids": len(multi_sids),
            "intersection_count": len(inter),
            "normalization": "Neo4j release-키 sectionId 에서 -Rel-NN- 성분 제거",
            "detail": inter_detail},
        "groups": group_records,
    }
    STATS_PATH.parent.mkdir(parents=True, exist_ok=True)
    services.publish(STATS_PATH, stats)
    print(f"[6] 산출 저장: {STATS_PATH.relative_to(_ROOT)}")
    print("S3_SCRIPT2_DONE EXIT=0")
