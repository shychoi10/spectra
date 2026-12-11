#!/usr/bin/env python3
"""01_release_supersession_demo.py — E-4 θ-무관 만료(release 대체) 전이 데모 + SI (RAN5)

Spec: docs/tsg/RAN/email/RAN5/phase-4/design-spec/anchor_health_spec.md
      §1(전이 계약: temporal_validity 재기입 금지 · 시각 원시비교 금지 · SI 분리 보고 ·
      신규 속성 stale_basis/stale_evidence/state_changed_run) §2.1(스코프 = IN_RELEASE_OF
      변형 보유 허브만 판정 가능, 나머지 = "판정 근거 미발견" 명시 보고) §2.2(만료 술어:
      경계 회의 M_r = release 표적 Tdoc 의 min meetingNumberInt → era_start(r) = 그 회의
      전체 Tdoc reservationDate 형식클래스별 결정론 파싱 후 median_low; active 앵커 a 는
      temporal_validity(a) < era_start(R_max(h)) 이면 stale; 비교는 UTC 정규화 값만)
      §2.3(기록·멱등·보존: 기존 6 계약 필드 불변, 엣지 생성/삭제 0, active+stale 보존)
      §8(구현 순서 1) §9(LLM·임베딩 0) §10(D-TTL·E-TTL·Qdrant 변경 0)
Ontology: ontology/schema/email-ontology.ttl (E층 분리 — D `ontology/schema/tdoc-ontology.ttl` FROZEN.
      본 스크립트는 두 TTL 모두 변경하지 않으며 기존 ANCHORS 엣지의 상태 속성만 갱신)
Cycle: Email Layer E-4 S3 — Script ①
배경: E-1 easy 앵커(EmailThread-[:ANCHORS {state:'active'}]->Spec 허브)는 생성 후 상태
      전이가 없었다. op3(5상태 전이) 상태머신 (A)의 θ-무관 구조적 전이 = release 대체: 허브 h 에
      최신 release 변형(R_max)이 있고 앵커의 temporal_validity 가 그 release 시대 시작
      (era_start) 이전이면 앵커가 가리키던 논의는 대체 판본에 속한다 → stale. 만료를
      시각 원시비교(temporal_validity < now)로 판정하는 것은 §1-② 금지 — 만료 근거는
      D-측 release 대체 사건뿐. era_start 는 Cypher min() 사전식 비교가 junk 값
      ("1902-06-22")에 취약하므로 형식클래스(iso / ampm M/D/Y / dmy24 D/M/Y) 결정론
      파싱 + median_low 로 도출한다. 이 로직을 검증한 probe 는 RAN1 트리에만 있다
      (scripts/tsg/RAN/email/RAN1/phase-4/verification/e4_s2_probe3_date_axis.py, RAN1 실측) —
      다섯 WG 사본이 같은 파싱 함수를 쓰며 다른 WG 트리에는 그 probe 가 없다.
사용: python3 scripts/tsg/RAN/email/RAN5/phase-4/neo4j/01_release_supersession_demo.py
      (Neo4j RAN5 필요 · Qdrant 접근 없음 · 재실행 멱등 — 추가 전이 0)
      재비준: ... 01_release_supersession_demo.py --ratify-scope [--ratify-transition] [--ratify-audit]
              --basis "<왜 다시 비준하는가>"
      (READ 세션으로 고른 절만 다시 재서 비준 계약에 새 기록 하나를 덧붙이고 끝낸다 — 전이 · 실행 기록
      쓰기 0. 옛 비준 기록은 그대로 남는다. 계약이 라이브와 다르면 spec 재검증을 거친 뒤에만 쓴다)
LLM 호출: 없음 (임베딩 포함 외부 API 호출 0 — Spec §9)

## Changelog
- 1.3.0: 재비준을 scope 밖 transition · audit 절로 넓혔다(`--ratify-transition` · `--ratify-audit`,
  scope_contract.ratify 공통 경로 · READ 세션 재측정 · 절마다 직전 대비 차이 기록). transition 은
  main 과 같은 술어를 쓰기 없이 재평가해 잰다. docstring 의 probe 경로가 RAN1 트리에만 있다는 사실을 적었다.
- 1.2.0: 스코프 계약을 실행 기록(STATS_PATH) 대신 docs 의 비준 계약(ratified_scope_contract.json)에서
  읽는다 — 실행 기록은 실행마다 다시 쓰여 다음 실행을 스스로 비준하게 만들고 git 밖이라 clone 에 없다.
  `--ratify-scope --basis` 재비준 경로 추가(append-only). 판정 가능 허브 이름이 없는 계약에서도
  판정 가능 허브 수를 대조한다.
- 1.1.0: 스코프 계약 리터럴(허브 수 · 모집단)을 비준 실행 기록의 허브별 모집단 대조로 교체.
- 1.0.0: 최초 작성.
"""
from __future__ import annotations

__version__ = "1.3.0"

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from neo4j import READ_ACCESS, GraphDatabase

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = _ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
NEO4J_URI = axis.bolt_uri("RAN5")
NEO4J_AUTH = credentials.neo4j_auth()
# 실행 기록 — 이 스크립트가 실행마다 다시 쓰는 산출이다. 계약이 아니다(아래 비준 계약을 본다).
STATS_PATH = _ROOT / "logs/tsg/RAN/email/RAN5/phase-4/s3_release_supersession_si_stats.json"
STALE_BASIS = "release_supersession"
WG = "RAN5"

# Spec §2.1 스코프 계약 = 비준된 모집단(허브별 앵커 수)이다. 그 정본은 docs 의 비준 계약 한 벌
# (scope_contract.contract_path)이고, 코드 리터럴도 실행 기록도 아니다 — 리터럴은 두 번째 정본이 되고,
# 실행 기록은 실행마다 다시 쓰이므로 그것을 계약으로 읽으면 다음 실행이 스스로를 비준한다.
# 라이브 KG 가 이 모집단과 다르면 spec 재검증 후 `--ratify-scope` 로 재비준하는 것이 먼저다(무단 진행 금지).
_CONTRACT_SRC = (axis.tree_path("scripts", tsg="RAN", track="email", root=_ROOT)
                 / "common" / "phase-4" / "scope_contract.py")
_spec = importlib.util.spec_from_file_location("email_e4_scope_contract", _CONTRACT_SRC)
scope_contract = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scope_contract)
SCOPE_DIFF_SHOW = 30  # ABORT 진단에 허브 이름을 보이는 개수(출력 길이 한정일 뿐 판정에는 쓰지 않음)
SCOPE_FIELDS = ("hubs_total", "hubs_decidable", "population", "population_decidable",
                "decidable", "undecidable")


def load_ratified_scope(wg: str = WG) -> dict:
    """비준 계약에서 Spec §2.1 스코프(모집단)의 현재 절을 읽는다.

    반환: hubs_total · hubs_decidable · population(active+stale 앵커 수) ·
    population_decidable(판정 가능 허브 앵커 수) · undecidable({허브: 앵커 수}) ·
    decidable({허브: 앵커 수} 또는 None) · ratified(어느 비준 기록인가).
    계약이 없거나 필드가 빠졌으면 대조할 정본이 없으므로 ABORT 한다(빈 대조로 통과시키지 않는다).
    decidable=None 은 판정 가능 허브 이름 없이 옮겨 온 계약(release-supersession 예외 실행 기록)이다
    — 이때 대조는 판정 가능 허브 수 · 판정 불능 허브 집합 · 판정 가능 앵커 수 · 전체 앵커 수로 한다.
    """
    scope, meta = scope_contract.current(wg, "scope")
    missing = [k for k in SCOPE_FIELDS if k not in scope]
    if missing:
        sys.exit(f"[ABORT] 비준 계약 scope 절에 필드 누락 {missing}: {meta['path']} seq={meta['seq']}")
    out = {k: scope[k] for k in SCOPE_FIELDS}
    out["ratified"] = meta
    return out


def scope_mismatches(ratified: dict, live_decidable: dict, live_undecidable: dict) -> list:
    """비준 모집단과 라이브 스코프의 차이를 허브 단위로 나열한다(빈 목록 = 일치)."""
    out = []

    def hub_diff(label, want, got):
        added = sorted(set(got) - set(want))
        removed = sorted(set(want) - set(got))
        changed = sorted(h for h in set(want) & set(got) if want[h] != got[h])
        if not (added or removed or changed):
            return
        out.append(f"{label}: 허브 {len(got)}/{len(want)} · 추가 {len(added)} · 제거 {len(removed)} "
                   f"· 앵커 수 변경 {len(changed)}")
        for name, hubs, fmt in (("추가", added, lambda h: f"{h}({got[h]})"),
                                ("제거", removed, lambda h: f"{h}({want[h]})"),
                                ("변경", changed, lambda h: f"{h}({want[h]}→{got[h]})")):
            if hubs:
                more = f" 외 {len(hubs) - SCOPE_DIFF_SHOW}" if len(hubs) > SCOPE_DIFF_SHOW else ""
                out.append(f"    {name}: " + ", ".join(fmt(h) for h in hubs[:SCOPE_DIFF_SHOW]) + more)

    live_pop_dec = sum(live_decidable.values())
    live_pop = live_pop_dec + sum(live_undecidable.values())
    if live_pop != ratified["population"]:
        out.append(f"모집단 앵커 {live_pop}/{ratified['population']}")
    if live_pop_dec != ratified["population_decidable"]:
        out.append(f"판정 가능 앵커 {live_pop_dec}/{ratified['population_decidable']}")
    if ratified["decidable"] is not None:
        hub_diff("판정 가능", ratified["decidable"], live_decidable)
    elif len(live_decidable) != ratified["hubs_decidable"]:
        out.append(f"판정 가능 허브 {len(live_decidable)}/{ratified['hubs_decidable']}")
    hub_diff("판정 근거 미발견", ratified["undecidable"], live_undecidable)
    return out

# ── reservationDate 형식클래스 결정론 파싱 (Spec §2.2; probe3 검증 로직) ──────────
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T")
AMPM_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4}) (\d{1,2}):(\d{2}):(\d{2}) (AM|PM)$")
DMY24_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4}) (\d{2}):(\d{2}):(\d{2})$")
_REL_NUM_RE = re.compile(r"^Rel-(\d+)$")


def parse_reservation(v: str):
    """형식클래스별 결정론 파싱 → (naive datetime|None, 클래스명).

    클래스 규칙은 값 단위 추측이 아니라 클래스 단위 실측 표본으로 고정(AM/PM 표본
    "11/30/2025 … PM" 월 30 불가 → M/D/Y; 24h 제로패딩 표본 "31/07/2025 …" 월 31 불가
    → D/M/Y). 비파싱 값은 제외 + 카운트 보고. 무표기 시각 = UTC 간주(Spec §2.2).
    """
    if not isinstance(v, str):
        return None, "unparsed"
    if ISO_RE.match(v):
        try:
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return None, "unparsed"
        # offset 이 붙은 값은 같은 순간의 UTC 로 바꾼 뒤 표기를 뗀다. 표기만 떼면
        # +09:00 은 9시간 늦게, -05:00 은 aware 로 남아 정렬에서 naive 와 섞인다.
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt, "iso"
    m = AMPM_RE.match(v)
    if m:
        mo, d, y, hh, mi, ss, ap = m.groups()
        if not 1 <= int(hh) <= 12:
            return None, "unparsed"
        h24 = int(hh) % 12 + (12 if ap == "PM" else 0)
        try:
            return datetime(int(y), int(mo), int(d), h24, int(mi), int(ss)), "ampm_mdy"
        except ValueError:
            return None, "unparsed"
    m = DMY24_RE.match(v)
    if m:
        d, mo, y, hh, mi, ss = m.groups()
        try:
            return datetime(int(y), int(mo), int(d), int(hh), int(mi), int(ss)), "dmy24"
        except ValueError:
            return None, "unparsed"
    return None, "unparsed"


def median_low(sorted_vals):
    """하위 중앙값(결정론; datetime 산술평균 회피)."""
    return sorted_vals[(len(sorted_vals) - 1) // 2]


def parse_temporal_validity(v):
    """앵커 temporal_validity → aware UTC datetime. (dt|None, naive 여부).

    offset 혼재 실측(+00:00/+08:00/+09:00) → offset 존재 시 UTC 로 변환, 무표기는
    UTC 간주(카운트 보고). 파싱 실패 = 그 엣지 판정 불능(전이 없음, 분리 보고).
    """
    if not isinstance(v, str) or not v:
        return None, False
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None, False
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc), True
    return dt.astimezone(timezone.utc), False


# ── Cypher (읽기 4 + 속성 SET 1; 엣지/노드 생성·삭제 0) ─────────────────────────
CY_AUDIT = """
MATCH (n) WITH count(n) AS nodes
MATCH ()-[r]->() WITH nodes, count(r) AS rels
MATCH ()-[a:ANCHORS]->()
RETURN nodes, rels, count(a) AS anchors_total,
       sum(CASE WHEN a.state = 'active' THEN 1 ELSE 0 END) AS active,
       sum(CASE WHEN a.state = 'stale' THEN 1 ELSE 0 END) AS stale,
       sum(CASE WHEN a.state = 'candidate' THEN 1 ELSE 0 END) AS candidate
"""

# 모집단 = 원 active 총량(재실행 시 active+stale) — 멱등 스코프 정의(Spec §2.3).
CY_SCOPE = """
MATCH (th:EmailThread)-[a:ANCHORS]->(h:Spec)
WHERE a.state IN ['active', 'stale'] AND h.specRelease IS NULL
WITH h, count(a) AS n_anchor
OPTIONAL MATCH (v:Spec)-[:IN_RELEASE_OF]->(h)
RETURN h.specNumber AS hub, n_anchor,
       [x IN collect(v.specRelease) WHERE x IS NOT NULL] AS variant_releases
ORDER BY hub
"""

CY_BOUNDARY = """
MATCH (t:Tdoc)-[:TARGET_RELEASE]->(r:Release)
MATCH (t)-[:PRESENTED_AT]->(m:Meeting)
RETURN r.releaseName AS rel, min(m.meetingNumberInt) AS boundary_mtg,
       count(DISTINCT t) AS n_tdocs
ORDER BY rel
"""

CY_MEETING_DATES = """
MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {meetingNumberInt: $mtg})
WHERE t.reservationDate IS NOT NULL
RETURN t.reservationDate AS v
"""

CY_HUB_EDGES = """
MATCH (th:EmailThread)-[a:ANCHORS]->(h:Spec {specNumber: $hub})
WHERE h.specRelease IS NULL AND a.state IN ['active', 'stale']
RETURN th.threadKey AS threadKey, a.state AS state, a.temporal_validity AS tv
"""

# 전이 = 속성 SET 만. state='active' 한정 매치 → 재실행 시 대상 0 = 멱등(Spec §2.3).
CY_TRANSITION = """
UNWIND $rows AS r
MATCH (th:EmailThread {threadKey: r.threadKey})-[a:ANCHORS]->(h:Spec {specNumber: $hub})
WHERE h.specRelease IS NULL AND a.state = 'active'
SET a.state = 'stale', a.stale_basis = $basis,
    a.stale_evidence = $evidence, a.state_changed_run = $run_ts
RETURN count(a) AS n
"""


def q(sess, cypher, **params):
    return [dict(r) for r in sess.run(cypher, **params)]


def rel_num(rel_name: str):
    m = _REL_NUM_RE.match(rel_name) if isinstance(rel_name, str) else None
    return int(m.group(1)) if m else None


def boundary_rows(sess):
    rows = q(sess, CY_BOUNDARY)
    if not rows or any(type(r["boundary_mtg"]) is not int for r in rows):
        raise ValueError("release boundary meeting 관측이 없거나 정수 형식이 아니다")
    return rows


def derive_era_starts(sess, releases_needed, boundary_by_rel):
    """release → (era_start naive-UTC datetime, 도출 근거 dict). Spec §2.2 2단계."""
    out = {}
    for rel in sorted(releases_needed):
        mtg = boundary_by_rel.get(rel)
        if mtg is None:
            out[rel] = (None, {"release": rel, "error": "boundary meeting 미도출"})
            continue
        vals = [r["v"] for r in q(sess, CY_MEETING_DATES, mtg=mtg)]
        parsed, cls_cnt, unparsed = [], {}, 0
        for v in vals:
            dt, cls = parse_reservation(v)
            cls_cnt[cls] = cls_cnt.get(cls, 0) + 1
            if dt is None:
                unparsed += 1
            else:
                parsed.append(dt)
        parsed.sort()
        era = median_low(parsed) if parsed else None
        out[rel] = (era, {
            "release": rel, "boundary_meeting": mtg, "n_reservation_values": len(vals),
            "format_classes": cls_cnt, "unparsed_excluded": unparsed,
            "parse_rate": round((len(vals) - unparsed) / len(vals), 6) if vals else None,
            "era_start": era.isoformat() if era else None,
            "method": "median_low(형식클래스 결정론 파싱된 reservationDate, 경계 회의 전체 Tdoc)",
        })
    return out


AUDIT_KEYS = ("nodes", "rels", "anchors_total", "active", "stale", "candidate")
RATIFY_SECTIONS = {
    "scope": "Spec §2.1 스코프(허브별 앵커 수)를 READ 세션으로 다시 잰다",
    "transition": "전이 계약(stale 총수 · SI · release-supersession 면제)을 READ 세션의 술어 재평가로 다시 잰다",
    "audit": "보존 감사 계약(stored = 실행 기록의 audit_after · live = 라이브 CY_AUDIT)을 다시 잰다",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _scope_of(rows):
    decidable = {r["hub"]: r["n_anchor"] for r in rows if r["variant_releases"]}
    undecidable = {r["hub"]: r["n_anchor"] for r in rows if not r["variant_releases"]}
    scope = {"hubs_total": len(rows), "hubs_decidable": len(decidable),
             "population": sum(decidable.values()) + sum(undecidable.values()),
             "population_decidable": sum(decidable.values()),
             "decidable": decidable, "undecidable": undecidable}
    return scope, decidable, undecidable


def _stored_si_record():
    """실행 기록(STATS_PATH)의 SI 와 출처 — 재측정값과 나란히 남길 대조용. 없으면 None."""
    if not STATS_PATH.exists():
        return None
    rec = json.loads(STATS_PATH.read_text(encoding="utf-8"))
    si = rec.get("si") or {}
    return {"path": scope_contract._rel(STATS_PATH), "sha256": _sha256(STATS_PATH),
            "run_ts": rec.get("run_ts"), "version": rec.get("version"),
            "si_value": si.get("si_value"), "numerator_stale": si.get("numerator_stale")}


def measure_transition(sess, rows, audit):
    """전이 계약을 READ 세션에서 다시 잰다 — main [3]~[5] 과 같은 술어를 쓰되 쓰기는 0 이다.

    stale_total = 판정 가능 허브에서 술어(tv < era_start(R_max))가 참인 엣지 수(전이를 돌렸을 때의 stale 수)다.
    라이브 stale 이 술어와 어긋나면(술어 거짓인 stale · tv 비파싱 stale · 스코프 밖 stale) 그래프 정합이
    먼저이므로 ABORT 한다. 라이브에 전이가 아직 안 걸린 상태(stale 0)면 그 사실을 measure 에 남긴다.
    """
    decidable = [r for r in rows if r["variant_releases"]]
    pop_decidable = sum(r["n_anchor"] for r in decidable)
    hub_rmax = {}
    for r in decidable:
        nums = [rel_num(x) for x in r["variant_releases"]]
        if any(n is None for n in nums):
            sys.exit(f"[ABORT] specRelease 형식 비인식: {r['hub']} {r['variant_releases']}")
        hub_rmax[r["hub"]] = f"Rel-{max(nums)}"
    boundary_by_rel = {r["rel"]: r["boundary_mtg"] for r in boundary_rows(sess)}
    sanity_rels = {f"Rel-{n}" for n in range(16, 21)} & set(boundary_by_rel)
    needed = set(hub_rmax.values()) | sanity_rels
    eras = derive_era_starts(sess, needed, boundary_by_rel)
    missing_eras = sorted(rel for rel in needed if eras[rel][0] is None)
    if missing_eras:
        sys.exit(f"[ABORT] 필요한 release era_start 도출 실패: {missing_eras}")
    seq_nums = [n for n in range(16, 21) if f"Rel-{n}" in eras]
    seq = [eras[f"Rel-{n}"][0] for n in seq_nums]
    if any(a is None for a in seq):
        sys.exit("[ABORT] Rel-16~20 era_start 도출 실패(None) — 데이터 무결성이 먼저다")
    # Match main(): equal eras also violate strict monotonicity and are exempt.
    inversions = [[seq_nums[i], seq_nums[i + 1]] for i in range(len(seq) - 1) if seq[i] >= seq[i + 1]]
    # 비단조 = main [4] 의 release-supersession EXEMPT 와 같은 판정(술어 미적용 → stale 0 · SI 미산출).
    exempt = bool(inversions)
    predicted = in_scope_stale = violations = 0
    for r in (decidable if not exempt else []):
        era_utc = eras[hub_rmax[r["hub"]]][0].replace(tzinfo=timezone.utc)
        for e in q(sess, CY_HUB_EDGES, hub=r["hub"]):
            tv_dt, _ = parse_temporal_validity(e["tv"])
            if tv_dt is None:
                violations += int(e["state"] == "stale")
                continue
            is_stale = tv_dt < era_utc
            predicted += int(is_stale)
            if e["state"] == "stale":
                in_scope_stale += 1
                violations += int(not is_stale)
    out_of_scope = audit["stale"] - in_scope_stale
    if violations or out_of_scope:
        sys.exit(f"[ABORT] 라이브 stale 정합 위반(술어 불일치·비파싱 {violations} · 스코프 밖 {out_of_scope}) "
                 "— 그래프 정합이 재비준보다 먼저다")
    value = {"stale_total": predicted,
             "si_value": (None if exempt
                          else round(predicted / pop_decidable, 6) if pop_decidable else None),
             "release_supersession_exempt": exempt}
    value["era_inversions"] = inversions
    measure = {"predicate_stale": predicted, "live_stale": audit["stale"],
               "transition_applied": audit["stale"] == predicted,
               "population_decidable": pop_decidable,
               "era_starts": {rel: ev.get("era_start") for rel, (_, ev) in sorted(eras.items())},
               "inversions": inversions, "stored_si_record": _stored_si_record()}
    return value, measure


def measure_audit(audit):
    """보존 감사 계약: stored = 실행 기록의 audit_after(01 실행 시점), live = 지금 READ 세션의 CY_AUDIT."""
    if not STATS_PATH.exists():
        sys.exit(f"[ABORT] 실행 기록 없음: {scope_contract._rel(STATS_PATH)} — 01 실행이 먼저다")
    rec = json.loads(STATS_PATH.read_text(encoding="utf-8"))
    before, after = rec.get("audit_before"), rec.get("audit_after")
    if not before or not after or any(k not in before or k not in after for k in AUDIT_KEYS):
        sys.exit(f"[ABORT] 실행 기록에 audit_before/audit_after 누락: {scope_contract._rel(STATS_PATH)}")
    kept = all(before[k] == after[k] for k in ("nodes", "rels", "anchors_total", "candidate")) and (
        before["active"] + before["stale"] == after["active"] + after["stale"])
    if not kept:
        sys.exit("[ABORT] 실행 기록의 보존 감사가 깨져 있다(before≠after) — stored 로 비준하지 않는다")
    value = {"stored": {k: after[k] for k in AUDIT_KEYS}, "live": {k: audit[k] for k in AUDIT_KEYS}}
    measure = {"stored_record": {"path": scope_contract._rel(STATS_PATH), "sha256": _sha256(STATS_PATH),
                                 "run_ts": rec.get("run_ts"), "version": rec.get("version")}}
    return value, measure


def ratify(sections, basis: str, run_ts: str) -> dict:
    """고른 절을 READ 세션으로 다시 재서 비준 계약에 새 기록 하나를 덧붙인다(그래프 · 실행 기록 쓰기 0).

    transition 은 라이브 스코프가 비준 scope 와 같을 때만(또는 같은 기록에서 scope 를 함께 다시 잴 때만)
    잰다 — 다른 스코프 위에서 잰 전이 계약은 짝이 맞지 않는다. 직전 계약과의 차이는 절마다 provenance 에 남는다.
    """
    prior = load_ratified_scope()
    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        with driver.session(default_access_mode=READ_ACCESS) as sess:
            audit = q(sess, CY_AUDIT)[0]
            rows = q(sess, CY_SCOPE)
            scope, decidable, undecidable = _scope_of(rows)
            scope_diff = scope_mismatches(prior, decidable, undecidable)
            measured, measure, diffs = {}, {"audit_at_measure": audit}, {}
            if "scope" in sections:
                measured["scope"], diffs["scope"] = scope, scope_diff
            if "transition" in sections:
                if scope_diff and "scope" not in sections:
                    meta = prior["ratified"]
                    sys.exit(f"[ABORT] 라이브 스코프가 비준 scope({meta['path']} seq={meta['seq']})와 다르다 — "
                             "--ratify-scope 를 함께 주거나 scope 재비준이 먼저다:\n  " + "\n  ".join(scope_diff))
                measured["transition"], measure["transition"] = measure_transition(sess, rows, audit)
            if "audit" in sections:
                measured["audit"], measure["audit"] = measure_audit(audit)
                prior_audit, _ = scope_contract.current(WG, "audit")
                if "manifest" in prior_audit:
                    m05 = scope_contract.load_measurement(Path(__file__).with_name("05_theta_manifest.py"))
                    measured["audit"]["manifest"], measure["audit"]["manifest"] = (
                        scope_contract.measure_manifest_section(m05))
                    scope_contract.check_manifest_audit(measured["audit"]["manifest"], audit)
    finally:
        driver.close()
    entry = scope_contract.ratify(
        WG, measured, script=f"{Path(__file__).name} {__version__}",
        kind="재측정 — READ 세션(CY_AUDIT · CY_SCOPE · 술어 재평가)", basis=basis,
        ratified_run=run_ts, measure=measure, diffs=diffs)
    print("[ratify] 전이 · 실행 기록 쓰기 0 — 전이는 재비준 뒤 옵션 없이 실행한다")
    return entry


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="E-4 release 대체 전이 데모 + SI (RAN5)")
    scope_contract.add_ratify_args(ap, RATIFY_SECTIONS)
    args = ap.parse_args(argv)
    args.ratify = scope_contract.selected_sections(ap, args, RATIFY_SECTIONS)
    return args


def main(argv=None):
    scope_contract.require_execution(globals())
    args = parse_args(argv)
    run_ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if args.ratify:
        ratify(args.ratify, args.basis, run_ts)
        return
    ratified = load_ratified_scope()
    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    stats = {"script": Path(__file__).name, "version": __version__, "run_ts": run_ts,
             "stale_basis": STALE_BASIS}
    try:
        with driver.session() as session, session.begin_transaction() as sess:
            audit_before = q(sess, CY_AUDIT)[0]
            stats["audit_before"] = audit_before
            print(f"[1] 사전 감사: nodes={audit_before['nodes']} rels={audit_before['rels']} "
                  f"anchors={audit_before['anchors_total']} (active={audit_before['active']} "
                  f"stale={audit_before['stale']} candidate={audit_before['candidate']})")

            # [2] 스코프 분해 (Spec §2.1) — 판정 가능(변형 보유) vs 판정 근거 미발견
            rows = q(sess, CY_SCOPE)
            decidable = [r for r in rows if r["variant_releases"]]
            undecidable = [r for r in rows if not r["variant_releases"]]
            population = sum(r["n_anchor"] for r in rows)
            pop_decidable = sum(r["n_anchor"] for r in decidable)
            print(f"[2] 스코프: 허브 {len(rows)} (판정 가능 {len(decidable)} / "
                  f"판정 근거 미발견 {len(undecidable)}) · 모집단 {population} "
                  f"(판정 가능 {pop_decidable})")
            if ratified["decidable"] is None:
                print("[2] 비준 계약에 판정 가능 허브 이름 없음(예외 실행 기록에서 옮김) — 판정 가능 허브 수 · "
                      "판정 불능 허브 집합 · 판정 가능 앵커 수 · 전체 앵커 수로 대조")
            mismatches = scope_mismatches(
                ratified, {r["hub"]: r["n_anchor"] for r in decidable},
                {r["hub"]: r["n_anchor"] for r in undecidable})
            if mismatches:
                meta = ratified["ratified"]
                sys.exit(f"[ABORT] 라이브 스코프가 Spec §2.1 비준 모집단({meta['path']} seq={meta['seq']}, "
                         f"비준 run={meta['ratified_run']})과 불일치 — spec 재검증 후 --ratify-scope 로 "
                         f"재비준 필요:\n  " + "\n  ".join(mismatches))
            stats["scope"] = {
                "hubs_total": len(rows), "hubs_decidable": len(decidable),
                "decidable_hubs": [{"hub": r["hub"], "n_anchor": r["n_anchor"],
                                    "variant_releases": sorted(r["variant_releases"])}
                                   for r in decidable]}

            # [3] R_max(h) — IN_RELEASE_OF 변형 specRelease 숫자부 최대 (Spec §2.2)
            hub_rmax = {}
            for r in decidable:
                nums = [rel_num(x) for x in r["variant_releases"]]
                if any(n is None for n in nums):
                    sys.exit(f"[ABORT] specRelease 형식 비인식: {r['hub']} {r['variant_releases']}")
                hub_rmax[r["hub"]] = f"Rel-{max(nums)}"

            # [4] 경계 회의 M_r 전수 + era_start (판정에 필요한 release + 단조성 sanity 구간)
            boundaries = boundary_rows(sess)
            boundary_by_rel = {r["rel"]: r["boundary_mtg"] for r in boundaries}
            global_min_mtg = min(r["boundary_mtg"] for r in boundaries)
            stats["boundary_meetings"] = boundaries
            stats["left_censored_releases"] = sorted(
                r["rel"] for r in boundaries if r["boundary_mtg"] == global_min_mtg)
            sanity_rels = {f"Rel-{n}" for n in range(16, 21)} & set(boundary_by_rel)
            needed = set(hub_rmax.values()) | sanity_rels
            eras = derive_era_starts(sess, needed, boundary_by_rel)
            missing_eras = sorted(rel for rel in needed if eras[rel][0] is None)
            if missing_eras:
                sys.exit(f"[ABORT] 필요한 release era_start 도출 실패: {missing_eras}")
            stats["era_starts"] = {rel: ev for rel, (_, ev) in sorted(eras.items())}
            for rel in sorted(needed):
                era, ev = eras[rel]
                print(f"[4] {rel}: M_r={ev.get('boundary_meeting')} era_start={ev.get('era_start')} "
                      f"파싱률={ev.get('parse_rate')} (제외 {ev.get('unparsed_excluded')})")
            # 전제 검사 (Spec §2.2): Rel-16~20 era_start.
            #   · 도출 실패(None) = 데이터 무결성 ABORT(파싱/집계 오류 — junk).
            #   · 값 존재 ∧ 엄격 단조 = release 시대 전제 성립 → 정상 만료 판정 진행.
            #   · 값 존재 ∧ 비단조 = release↔회의 매핑이 비순차(적합성시험 WG 등에서
            #     오래된 release 가 최근 회의 TDoc 을 보유)라 시대 경계가 release 번호와
            #     시간순으로 정렬되지 않음 → 만료 술어의 단조-era 전제 불성립. 신뢰 불가한
            #     stale 을 짓는 대신 WG-수준 release-supersession EXEMPT 로 정직 보고
            #     (Spec §1-③·§2.1 "판정 불능을 만료 아님으로 접지 않는다"의 WG-수준 적용).
            seq_rels = [f"Rel-{n}" for n in range(16, 21) if f"Rel-{n}" in eras]
            seq = [eras[r][0] for r in seq_rels]
            if any(a is None for a in seq):
                sys.exit("[ABORT] sanity 실패: Rel-16~20 era_start 도출 실패(None) — 데이터 무결성")
            exempt = not all(x < y for x, y in zip(seq, seq[1:]))
            if exempt:
                inversions = [f"{seq_rels[i]}({seq[i].date()})>={seq_rels[i+1]}({seq[i+1].date()})"
                              for i in range(len(seq) - 1) if seq[i] >= seq[i + 1]]
                stats["release_supersession_exempt"] = {
                    "exempt": True,
                    "reason": "Rel-16~20 era_start 비단조 — release-회의 비순차 매핑으로 "
                              "단조-era 전제 불성립",
                    "inversions": inversions,
                    "era_starts_checked": {r: seq[i].isoformat() for i, r in enumerate(seq_rels)},
                }
                print(f"[4] release-supersession EXEMPT: era_start 비단조 {inversions} "
                      f"→ 만료 판정 미적용(stale 무변경 · SI=N/A, 정직 보고)")
            else:
                stats["release_supersession_exempt"] = {"exempt": False}
                print("[4] 전제 PASS: Rel-16~20 era_start 엄격 단조")

            # [5] 술어 평가 (Spec §2.2) — temporal_validity(a) < era_start(R_max(h)), UTC
            per_hub, transitions = [], {}
            n_tv_naive = n_tv_unparsable = n_stale_target = 0
            for r in (decidable if not exempt else []):
                hub, rmax = r["hub"], hub_rmax[r["hub"]]
                era_naive, era_ev = eras[rmax]
                era_utc = era_naive.replace(tzinfo=timezone.utc)
                edges = q(sess, CY_HUB_EDGES, hub=hub)
                to_stale, kept, unparsable = [], 0, 0
                for e in edges:
                    tv_dt, was_naive = parse_temporal_validity(e["tv"])
                    if tv_dt is None:
                        unparsable += 1
                        if e["state"] == "stale":
                            sys.exit(f"[ABORT] 정합 위반: stale 엣지 tv 비파싱 hub={hub}")
                        continue
                    n_tv_naive += int(was_naive)
                    is_stale = tv_dt < era_utc
                    if e["state"] == "stale" and not is_stale:
                        sys.exit(f"[ABORT] 정합 위반: 술어 False 인 기존 stale 엣지 hub={hub}")
                    if e["state"] == "active" and is_stale:
                        to_stale.append({"threadKey": e["threadKey"]})
                    elif e["state"] == "active":
                        kept += 1
                n_tv_unparsable += unparsable
                n_stale_target += len(to_stale)
                evidence = json.dumps({
                    "hub": hub, "r_max": rmax,
                    "boundary_meeting": era_ev["boundary_meeting"],
                    "era_start": era_ev["era_start"],
                    "predicate": "temporal_validity < era_start(R_max(hub)) [UTC 정규화]",
                    "era_method": era_ev["method"],
                }, ensure_ascii=False, sort_keys=True)
                transitions[hub] = ({"rows": to_stale, "evidence": evidence})
                per_hub.append({"hub": hub, "r_max": rmax, "n_anchor": r["n_anchor"],
                                "pre_stale": sum(1 for e in edges if e["state"] == "stale"),
                                "new_stale": len(to_stale), "kept_active": kept,
                                "tv_unparsable": unparsable})
            stats["per_hub"] = per_hub
            stats["undecidable_hubs"] = [
                {"hub": r["hub"], "n_anchor": r["n_anchor"],
                 "reason": "IN_RELEASE_OF 변형 미보유 — 판정 근거 미발견(만료 아님 단정 금지)"}
                for r in undecidable]
            print(f"[5] 술어 평가: 전이 대상 {n_stale_target} · tv 무표기(UTC 간주) {n_tv_naive} "
                  f"· tv 비파싱(판정 불능) {n_tv_unparsable}")

            # [6] 전이 쓰기 (Spec §2.3) — 속성 SET 만, active 한정 매치 = 멱등
            written = 0
            for hub, t in transitions.items():
                if not t["rows"]:
                    continue
                res = q(sess, CY_TRANSITION, rows=t["rows"], hub=hub,
                        basis=STALE_BASIS, evidence=t["evidence"], run_ts=run_ts)
                written += res[0]["n"]
            if written != n_stale_target:
                sys.exit(f"[ABORT] 전이 기록 불일치: 대상 {n_stale_target} vs 기록 {written}")
            print(f"[6] 전이 기록: {written} 엣지 SET (생성/삭제 0)")

            # [7] 보존 감사 + SI (Spec §1-③·§2.3)
            audit_after = q(sess, CY_AUDIT)[0]
            stats["audit_after"] = audit_after
            ok = (audit_after["nodes"] == audit_before["nodes"]
                  and audit_after["rels"] == audit_before["rels"]
                  and audit_after["anchors_total"] == audit_before["anchors_total"]
                  and audit_after["candidate"] == audit_before["candidate"]
                  and audit_after["active"] + audit_after["stale"]
                      == audit_before["active"] + audit_before["stale"])
            if not ok:
                sys.exit(f"[ABORT] 보존 감사 실패: before={audit_before} after={audit_after}")
            stale_total = audit_after["stale"]
            # exempt WG 는 release 시대 전제 불성립 → SI 미산출(N/A). 신뢰 불가한 0.0 을
            # "만료 없음"으로 접지 않는다(Spec §2.1 정직 원칙의 WG-수준 적용).
            si_value = (None if exempt
                        else round(stale_total / pop_decidable, 6) if pop_decidable else None)
            stats["si"] = {
                "definition": "SI = |stale| / |판정 가능 모집단| (Spec §1-③; 판정 불능 분모 제외)",
                "release_supersession_exempt": exempt,
                "numerator_stale": stale_total,
                "denominator_decidable_population": pop_decidable,
                "si_value": si_value,
                "population_total_active_origin": population,
                "undecidable_hub_count": len(undecidable),
                "undecidable_anchor_count": population - pop_decidable,
                "edge_level_undecidable_tv_unparsable": n_tv_unparsable,
                "tv_naive_assumed_utc": n_tv_naive,
                "note": ("release-supersession EXEMPT(비단조 시대) — SI 미산출; 만료 판정 미적용"
                         if exempt else
                         "판정 불능은 '만료 아님'이 아니라 '판정 근거 미발견'으로 보고(Spec §2.1)"),
            }
            print(f"[7] 보존 PASS: active+stale={audit_after['active'] + audit_after['stale']} "
                  f"(원 active {audit_before['active'] + audit_before['stale']}) · "
                  f"candidate={audit_after['candidate']} 불변 · "
                  f"SI={stats['si']['si_value']} ({stale_total}/{pop_decidable})")

            # [8] 멱등 검증 — 재평가 시 active 이면서 술어 True 인 엣지 0
            #     (exempt WG 는 술어 미적용 → 검증 대상 없음, 전이 0 이 자명히 멱등).
            residual = stale_in_decidable = 0
            for r in (decidable if not exempt else []):
                era_utc = eras[hub_rmax[r["hub"]]][0].replace(tzinfo=timezone.utc)
                for e in q(sess, CY_HUB_EDGES, hub=r["hub"]):
                    tv_dt, _ = parse_temporal_validity(e["tv"])
                    if e["state"] == "active" and tv_dt is not None and tv_dt < era_utc:
                        residual += 1
                    if e["state"] == "stale":
                        stale_in_decidable += 1
            if residual:
                sys.exit(f"[ABORT] 멱등 검증 실패: 미전이 잔여 {residual}")
            stats["idempotency"] = {
                "residual_active_satisfying_predicate": 0,
                "rerun_transitions": ("N/A (release-supersession EXEMPT — 술어 미적용)" if exempt
                                      else "0 (state='active' 한정 매치)")}
            print("[8] 멱등 검증 PASS: 잔여 전이 대상 0"
                  + (" (EXEMPT — 술어 미적용)" if exempt else ""))

            # [8b] 범위 불변식 — stale 은 판정 가능 허브 안에만 있다. 판정 근거 미발견 허브의
            #      stale 은 0 이어야 하고, EXEMPT WG 는 술어를 쓰지 않으므로 전체 stale 이 0 이어야 한다.
            stale_outside = audit_after["stale"] - stale_in_decidable
            if stale_outside:
                sys.exit(f"[ABORT] 범위 불변식 실패: 판정 범위 밖 stale {stale_outside}"
                         + (" (EXEMPT WG 는 stale 0 이어야 한다)" if exempt else ""))
            stats["invariants"] = {
                "active_plus_stale_preserved": True,
                "decidable_active_satisfying_predicate": 0,
                "stale_outside_decidable_hubs": 0,
                "stale_in_decidable_hubs": stale_in_decidable,
                "exempt_requires_zero_stale": exempt,
            }
            print(f"[8b] 범위 불변식 PASS: 판정 범위 밖 stale 0 (판정 가능 허브 stale {stale_in_decidable})")
            # 모든 허브의 전이와 보존 검사가 함께 성공했을 때만 상태를 저장한다.
            sess.commit()

    finally:
        driver.close()
    STATS_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(STATS_PATH, stats)
    print(f"[9] 산출 저장: {STATS_PATH.relative_to(_ROOT)}")
    print("S3_SCRIPT1_DONE EXIT=0")


if __name__ == "__main__":
    main()
