#!/usr/bin/env python3
"""05_theta_manifest.py — E-4 θ 도출(§3) + 게이트형 candidate manifest(§4) + drift/coherence 등재(§6-4·§7-3) (RAN5)

Spec: docs/tsg/RAN/email/RAN5/phase-4/design-spec/anchor_health_spec.md
      §3-1(θ_approve/θ_hold = 의미 3채널(tdoc/resolution/section)만 채널별 도출.
        θ_approve = corroborated-true 부분집합 vs 나머지의 relevance 분포 교차 경계
        — 두 부분집합을 각자 크기로 정규화한 밀도의 상단 우세 경계(임의 상수 0);
        전체 분포가 유의 이봉이면 valley 와 비교해 높은 쪽. θ_hold = corroborated-true
        분포의 하위 support 경계(정확 min) + E-3 잡음 바닥과의 정합 병기)
      §3-2(결정론 채널(meeting/agenda/cr 중 이 WG 에 실재하는 것)은 θ 부적용 —
        match_key 재계산 일치 + 타깃 노드 라벨 검사로 대체, 재검증 경로를 기록.
        채널 구성은 WG 마다 다르며(예: agenda 무앵커 WG) 레지스트리가 실재분만 검증)
      §3-3(θ_drift = §7 TDS 실측 분포에서 도출 — 유의 이봉이면 valley, 아니면
        Tukey 상단 울타리 Q3+1.5·IQR. 분기 자체를 기록)
      §3-4(적용 경계: 본 산출 = manifest 리포트 전용. θ-기반 자동 상태 쓰기는
        phase-1 spec §7.2-4 (iii) 결정 영역 ⑤로 이연 — Neo4j 쓰기 0)
      §4-1(스칼라 가중합 candidate_score 기각 — 가중치 학습 라벨 부재. 대체 =
        연속 성분 relevance_score + corroboration boolean 게이트)
      §4-2(게이트: tdoc=cbm∨cmm∨cbtd / resolution=cmm∨cbtd / section=cbtd;
        cso(double)는 게이트 제외 — 분포 기록만)
      §4-3(informal 승격 예외 병기 — source_tier 실측; 실측 0이면 vacuous 명기)
      §6-4(SCI 위반 = θ_coherence 미만 "표기만" — 정적 1회 산출엔 복수 주기가
        없으므로 보정 큐 생성 금지. θ_coherence = 채널별 SCI 분포 Tukey 하단
        울타리 Q1−1.5·IQR — E-3 stoplist 울타리와 동일한 통계 관행)
      §7-3(section 채널 anchored ∩ 다중-변형 교집합 절 중 pair TDS ≥ θ_drift 인
        절만 stale-검토 등재 — 자동 상태 쓰기 없음) §7-4(Spec 허브 제외 유지)
      §9(LLM·임베딩 0) §10(읽기 전용 — Neo4j 상태 쓰기 0 · Qdrant 쓰기 0)
Ontology: ontology/schema/email-ontology.ttl (E층 분리 — D `ontology/schema/tdoc-ontology.ttl` FROZEN.
      E↔D 연결은 ANCHORS 엣지뿐이며 본 스크립트는 그 엣지 속성(relevance_score ·
      corroboration boolean · match_key · source_tier)과 기존 S3 산출 로그(TDS/SCI)만
      읽어 θ 4종과 would-be 전이 카운트를 리포트한다 — DB 상태 쓰기 0)
Cycle: Email Layer E-4 S3 — Script ⑤ (§8 체인 마지막: θ_drift 가 ② TDS 분포를,
      θ_coherence 가 ③ SCI 분포를, manifest 게이트가 ① 이후 state 분해를 요구)
배경: E-3 θ 는 "의미 후보 유지에 필요한 최소 유사도"(잡음 p95 vs 이봉 valley)였고, E-4 θ 는
      "유지된 후보의 승격/보류/retire 경계"다 — 분포를 이분하는 기준이
      corroboration 게이트(§4)라서 별도 도출이 맞다. 모든 임계는 실측 분포에서만
      도출하고(하드코딩 0 — CQ-4-8), 조작적 규칙(FD 히스토그램·3-빈 평활·이봉
      유의성)은 E-3 02_derive_theta_prune.py 선례 알고리즘을 그대로 재사용한다.
      section 채널은 release 변형이 chunk 당 동일 relevance 를 공유(E-3 선례는
      cid-dedupe) — 본 스크립트의 판정 대상은 엣지 개별이므로 분포도 엣지 단위로
      쓰되, cid 내 (relevance, 게이트) 균일성을 실측해 함께 기록한다.
사용: python3 scripts/tsg/RAN/email/RAN5/phase-4/neo4j/05_theta_manifest.py
      (Neo4j RAN5 bolt 7691 필요 · 읽기 전용 · 재실행 시 결정론 동일 산출)
LLM 호출: 없음 (임베딩 포함 외부 API 호출 0 — Spec §9)
"""
from __future__ import annotations

__version__ = "1.0.0"

import json
import math
import sys
from collections import Counter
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
WG = "RAN5"
_E4_COMMON = _ROOT / "scripts/tsg/RAN/email/common/phase-4"
if str(_E4_COMMON) not in sys.path:
    sys.path.insert(0, str(_E4_COMMON))
import scope_contract  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
NEO4J_URI = axis.bolt_uri("RAN5")
NEO4J_AUTH = credentials.neo4j_auth()
TDS_STATS_PATH = _ROOT / "logs/tsg/RAN/email/RAN5/phase-4/s3_tds_stats.json"
SCI_STATS_PATH = _ROOT / "logs/tsg/RAN/email/RAN5/phase-4/s3_sci_stats.json"
E3_THETA_PATH = _ROOT / "logs/tsg/RAN/email/RAN5/phase-3/s4_theta_derivation.json"
OUT_PATH = _ROOT / "logs/tsg/RAN/email/RAN5/phase-4/s3_theta_manifest.json"

# ── 과거 개발 환경의 실측 기록(직접 함수 호출 호환용; main은 현재 scope 계약만 사용).
#    아래 기록(직전 스크립트 ①~④ + E-3 산출에서 실측 — 불일치 = 코퍼스 변동이므로 ABORT.
#    rels·anchors·candidate 는 E-3 결정론 cr 채널 증설분을 반영, Spec §5-4)
EXPECTED_GRAPH = {"nodes": 231_573, "rels": 1_322_616, "anchors": 253_822}
# provisional 23 = Delegate→Contact contact 채널 앵커. E-1 로더가 맨 SAME_AS_CONTACT
# 엣지를 앵커 링크로 전환하면서 편입됐다(단일 브리지 불변식 · E-CQ2-5). 노드·관계
# 총량은 불변 — 엣지 타입만 바뀌었기 때문이다. 의미채널(EXPECTED_CHANNELS)은 candidate
# 한정 집계라 contact 는 들어오지 않는다. stale 키 부재 = 이 WG 는 release-supersession
# EXEMPT(비단조 시대 타임라인, 스크립트 ① 참조) → stale 앵커 미생성, easy 전부 active.
EXPECTED_STATES = {"candidate": 250_494, "active": 3_305, "provisional": 23}
# candidate 채널 분포 = 이 WG 에 실재하는 채널만 등재한다(agenda 무앵커 WG 는 agenda
# 키 자체가 부재 — 결정론 채널 레지스트리가 EXPECTED_CHANNELS 멤버십으로 필터).
EXPECTED_CHANNELS = {"tdoc": 6_616, "resolution": 2_420, "section": 2_276,
                     "meeting": 4_237, "cr": 234_945}
# corroboration boolean true 카운트(coalesce(·,false) 적용 후)
EXPECTED_CORR = {
    "tdoc": {"cbm": 262, "cmm": 169, "cbtd": 3_943},
    "resolution": {"cbm": 0, "cmm": 31, "cbtd": 1_708},
    "section": {"cbm": 0, "cmm": 0, "cbtd": 1_586},
}
EXPECTED_TDS = {"pairs": 2_395, "basis": 1_990, "excluded": 405, "intersection": 112}
EXPECTED_SCI_ENTITIES = 547

SEM_CHANNELS = ("tdoc", "resolution", "section")
SCI_CHANNELS = ("tdoc", "resolution", "section", "easy")
# §4-2 corroboration 게이트 — 채널별 유효 신호(스칼라 가중합 기각의 대체)
GATE = {"tdoc": ("cbm", "cmm", "cbtd"),
        "resolution": ("cmm", "cbtd"),
        "section": ("cbtd",)}

# ── Cypher (집계와 per-row 표현식을 한 RETURN 에 섞으면 암묵 grouping 으로 다중
#    행이 나온다 — 집계는 sum(CASE WHEN ...) 로 묶고 .single(strict=True) 로 받는다)
CY_NODES = "MATCH (n) RETURN count(n) AS n"
CY_RELS = "MATCH ()-[r]->() RETURN count(r) AS n"
CY_STATES = "MATCH ()-[a:ANCHORS]->() RETURN a.state AS state, count(*) AS n"
CY_CHANNELS = ("MATCH ()-[a:ANCHORS]->() WHERE a.state = 'candidate' "
               "RETURN a.channel AS ch, count(*) AS n")
CY_TIERS = "MATCH ()-[a:ANCHORS]->() RETURN a.source_tier AS tier, count(*) AS n"
CY_SEM_ROWS = """
MATCH ()-[a:ANCHORS]->()
WHERE a.state = 'candidate' AND a.channel = $ch
RETURN a.relevance_score AS r,
       coalesce(a.corr_bracketId_match, false) AS cbm,
       coalesce(a.corr_meeting_match, false) AS cmm,
       coalesce(a.corr_bracketId_tdoc_direct, false) AS cbtd,
       a.corr_subject_overlap AS cso,
       a.source_tier AS tier,
       a.context_chunk_id AS cid
"""
CY_DET_MEETING = """
MATCH ()-[a:ANCHORS]->(m:Meeting)
WHERE a.state = 'candidate' AND a.channel = 'meeting'
RETURN count(*) AS n,
       sum(CASE WHEN a.match_key = m.canonicalMeetingNumber THEN 1 ELSE 0 END) AS ok
"""
CY_DET_MEETING_BAD = """
MATCH ()-[a:ANCHORS]->(t)
WHERE a.state = 'candidate' AND a.channel = 'meeting' AND NOT t:Meeting
RETURN count(*) AS bad
"""
CY_DET_MEETING_SAMPLES = """
MATCH ()-[a:ANCHORS]->(m:Meeting)
WHERE a.state = 'candidate' AND a.channel = 'meeting'
  AND NOT a.match_key = m.canonicalMeetingNumber
RETURN a.match_key AS match_key, m.canonicalMeetingNumber AS target
LIMIT 5
"""
CY_DET_AGENDA = """
MATCH ()-[a:ANCHORS]->(ai:AgendaItem)
WHERE a.state = 'candidate' AND a.channel = 'agenda'
RETURN count(*) AS n,
       sum(CASE WHEN a.match_key =
             ('RAN5#' + toString(ai.meetingNumber) + '/AI ' + toString(ai.agendaNumber))
           THEN 1 ELSE 0 END) AS ok
"""
CY_DET_AGENDA_BAD = """
MATCH ()-[a:ANCHORS]->(t)
WHERE a.state = 'candidate' AND a.channel = 'agenda' AND NOT t:AgendaItem
RETURN count(*) AS bad
"""
CY_DET_AGENDA_SAMPLES = """
MATCH ()-[a:ANCHORS]->(ai:AgendaItem)
WHERE a.state = 'candidate' AND a.channel = 'agenda'
  AND NOT a.match_key =
      ('RAN5#' + toString(ai.meetingNumber) + '/AI ' + toString(ai.agendaNumber))
RETURN a.match_key AS match_key,
       ('RAN5#' + toString(ai.meetingNumber) + '/AI ' + toString(ai.agendaNumber)) AS recomputed
LIMIT 5
"""
CY_DET_CR = """
MATCH ()-[a:ANCHORS]->(c:CR)
WHERE a.state = 'candidate' AND a.channel = 'cr'
RETURN count(*) AS n,
       sum(CASE WHEN a.match_key = toUpper(c.tdocNumber) THEN 1 ELSE 0 END) AS ok
"""
CY_DET_CR_BAD = """
MATCH ()-[a:ANCHORS]->(t)
WHERE a.state = 'candidate' AND a.channel = 'cr' AND NOT t:CR
RETURN count(*) AS bad
"""
CY_DET_CR_SAMPLES = """
MATCH ()-[a:ANCHORS]->(c:CR)
WHERE a.state = 'candidate' AND a.channel = 'cr'
  AND NOT a.match_key = toUpper(c.tdocNumber)
RETURN a.match_key AS match_key, toUpper(c.tdocNumber) AS recomputed
LIMIT 5
"""


def abort(msg: str) -> None:
    print(f"ABORT: {msg}")
    sys.exit(1)


# ── 통계 함수 — E-3 scripts/tsg/RAN/email/RAN5/phase-3/neo4j/02_derive_theta_prune.py
#    와 동일 알고리즘(선례 재사용, self-contained 복제). 이봉 유의성의 3·sqrt(높이)는
#    계수 잡음 3σ 기준 — 통계 관행이지 조정 가능 파라미터가 아니다.

def require_finite(values, label):
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in values):
        abort(f"{label}: 유한 숫자가 아닌 값 발견")


def percentile(sorted_vals, q):
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f))


def fd_params(scores):
    """Freedman-Diaconis 빈폭 파라미터(미반올림 — 부분집합 재비닝의 산술 일치용)."""
    require_finite(scores, "FD 분포")
    if not scores:
        return None
    xs = sorted(scores)
    n = len(xs)
    q1, q3 = percentile(xs, 0.25), percentile(xs, 0.75)
    iqr = q3 - q1
    lo, hi = xs[0], xs[-1]
    h = 2 * iqr / (n ** (1 / 3)) if iqr > 0 else 0.0
    if h <= 0 or hi <= lo:  # 퇴화 분포 방어
        return None
    nbins = max(1, math.ceil((hi - lo) / h))
    return {"lo": lo, "hi": hi, "h": h, "nbins": nbins,
            "stats": {"n": n, "min": round(lo, 6), "max": round(hi, 6),
                      "median": round(percentile(xs, 0.5), 6),
                      "q1": round(q1, 6), "q3": round(q3, 6)}}


def bin_counts(vals, lo, h, nbins):
    c = [0] * nbins
    for x in vals:
        c[min(int((x - lo) / h), nbins - 1)] += 1
    return c


def smooth_and_peaks(counts):
    """3-빈 이동평균 평활 + 국소 최대(평탄부는 좌측 대표)."""
    sm = []
    for i in range(len(counts)):
        w = counts[max(0, i - 1): i + 2]
        sm.append(sum(w) / len(w))
    peaks = []
    for i in range(len(sm)):
        left = sm[i - 1] if i > 0 else -1.0
        right = sm[i + 1] if i + 1 < len(sm) else -1.0
        if sm[i] > left and sm[i] >= right:
            peaks.append(i)
    return sm, peaks


def bimodal_valley(sm, peaks, edges):
    """두 최고 봉우리 사이 최저점. 유의성 = 2봉 persistence > 3·sqrt(2봉 높이)."""
    if len(peaks) < 2:
        return None
    top2 = sorted(peaks, key=lambda i: sm[i], reverse=True)[:2]
    a, b = sorted(top2)
    if b - a < 2:
        return None
    v = min(range(a + 1, b), key=lambda i: sm[i])
    p2 = min(sm[a], sm[b])
    persistence = p2 - sm[v]
    if persistence <= 3 * math.sqrt(max(p2, 1.0)):
        return None
    return {"peak_bins": [a, b],
            "peak_scores": [round((edges[a] + edges[a + 1]) / 2, 6),
                            round((edges[b] + edges[b + 1]) / 2, 6)],
            "valley_bin": v,
            "valley_score": round((edges[v] + edges[v + 1]) / 2, 6),
            "persistence": round(persistence, 2)}


def tukey_fences(sorted_vals):
    if not sorted_vals:
        abort("Tukey 분포가 비어 있음")
    require_finite(sorted_vals, "Tukey 분포")
    q1 = percentile(sorted_vals, 0.25)
    q3 = percentile(sorted_vals, 0.75)
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def dist_summary(vals):
    require_finite(vals, "분포 요약")
    xs = sorted(vals)
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "min": round(xs[0], 6),
            "q1": round(percentile(xs, 0.25), 6),
            "median": round(percentile(xs, 0.5), 6),
            "q3": round(percentile(xs, 0.75), 6),
            "p95": round(percentile(xs, 0.95), 6),
            "max": round(xs[-1], 6)}


# ── 회수 / 감사

def grouped_counts(session, cypher, key):
    counts = {}
    for row in session.run(cypher):
        identity, count = row[key], row["n"]
        if (not isinstance(identity, str) or not identity.strip() or identity in counts
                or type(count) is not int or count <= 0):
            abort(f"{key} 집계: 신원 중복/누락 또는 양의 정수 계약 위반")
        counts[identity] = count
    return counts


def run_audit(session):
    nodes = session.run(CY_NODES).single(strict=True)["n"]
    rels = session.run(CY_RELS).single(strict=True)["n"]
    states = grouped_counts(session, CY_STATES, "state")
    channels = grouped_counts(session, CY_CHANNELS, "ch")
    if any(type(v) is not int or v < 0 for v in (nodes, rels)):
        abort("그래프 감사: node/rel은 0 이상 정수여야 함")
    return {"nodes": nodes, "rels": rels, "anchors": sum(states.values()),
            "states": states, "candidate_channels": channels}


def gate_audit(audit, expected=None):
    expected = expected if expected is not None else {"graph": EXPECTED_GRAPH, "states": EXPECTED_STATES, "channels": EXPECTED_CHANNELS}
    graph, states, channels = expected["graph"], expected["states"], expected["channels"]
    if audit["nodes"] != graph["nodes"]:
        abort(f"nodes {audit['nodes']} != {graph['nodes']}")
    if audit["rels"] != graph["rels"]:
        abort(f"rels {audit['rels']} != {graph['rels']}")
    if audit["anchors"] != graph["anchors"]:
        abort(f"anchors {audit['anchors']} != {graph['anchors']}")
    if audit["states"] != states:
        abort(f"states {audit['states']} != {states}")
    if audit["candidate_channels"] != channels:
        abort(f"candidate channels {audit['candidate_channels']} != {channels}")


def fetch_semantic(session, ch):
    """candidate 의미채널 엣지 전량: (r, gate, cbm, cmm, cbtd, cso, tier, cid)."""
    rows = []
    for rec in session.run(CY_SEM_ROWS, ch=ch):
        require_finite([rec["r"]], f"[{ch}] relevance_score")
        if rec["cso"] is not None:
            require_finite([rec["cso"]], f"[{ch}] corr_subject_overlap")
        if any(type(rec[sig]) is not bool for sig in ("cbm", "cmm", "cbtd")):
            abort(f"[{ch}] corroboration 신호는 boolean이어야 함")
        if not all(isinstance(rec[key], str) and rec[key].strip() for key in ("tier", "cid")):
            abort(f"[{ch}] source_tier/context_chunk_id 신원 누락 또는 문자열 계약 위반")
        gate = any(rec[sig] for sig in GATE[ch])
        rows.append((rec["r"], gate, rec["cbm"], rec["cmm"], rec["cbtd"],
                     rec["cso"], rec["tier"], rec["cid"]))
    return rows


def corro_summary(ch, rows, expected=None):
    """corroboration 신호 카운트(계약 게이트) + cso 분포 + tier 실측."""
    corroboration = EXPECTED_CORR if expected is None else expected
    got = {"cbm": sum(1 for t in rows if t[2]),
           "cmm": sum(1 for t in rows if t[3]),
           "cbtd": sum(1 for t in rows if t[4])}
    if got != corroboration[ch]:
        abort(f"[{ch}] corroboration true 카운트 {got} != {corroboration[ch]}")
    if any(t[0] is None for t in rows):
        abort(f"[{ch}] relevance_score null 존재")
    cso_vals = [t[5] for t in rows if t[5] is not None]
    tiers = dict(Counter(t[6] for t in rows))
    gate_true = sum(1 for t in rows if t[1])
    return {"signals_true": got, "gate_true": gate_true,
            "gate_false": len(rows) - gate_true,
            "cso": {**dist_summary(cso_vals),
                    "n_nonnull": len(cso_vals),
                    "n_positive": sum(1 for v in cso_vals if v > 0),
                    "note": "게이트 제외 — 분포 기록만(§4-2)"},
            "source_tier": tiers}


# ── θ 도출

def derive_theta_approve(ch, rows):
    """§3-1: corroborated-true vs 나머지 정규화 밀도의 상단 우세 경계(+이봉 valley 비교)."""
    true_s = [t[0] for t in rows if t[1]]
    rest_s = [t[0] for t in rows if not t[1]]
    if not true_s or not rest_s:
        abort(f"[{ch}] true/rest 부분집합 중 빈 쪽 존재 — 교차 경계 정의 불가")
    params = fd_params(true_s + rest_s)
    if params is None:
        abort(f"[{ch}] 퇴화 분포 — FD 빈폭 정의 불가")
    lo, h, nbins = params["lo"], params["h"], params["nbins"]
    edges = [lo + i * h for i in range(nbins + 1)]
    ct = bin_counts(true_s, lo, h, nbins)
    cr = bin_counts(rest_s, lo, h, nbins)
    dt = [c / len(true_s) for c in ct]
    dr = [c / len(rest_s) for c in cr]
    smt, _ = smooth_and_peaks(dt)
    smr, _ = smooth_and_peaks(dr)
    # 상단부터 true 밀도 >= rest 밀도가 유지되는 최대 연속 suffix 의 하단 빈 경계.
    # 우세 경합은 두 분포가 모두 원시 지지를 갖는 빈에서만 정의된다 — 한쪽 원시 카운트가
    # 0 인 빈의 smt/smr 은 3-빈 평활이 이웃에서 옮겨 온 잔상이라 native 밀도가 아니며,
    # 그 잔상만으로 우세를 뒤집으면 suffix 가 조기 절단된다(단발 rest 엣지 하나가
    # 상단 공백/희소 tail 에 번져 true 우세 suffix 를 끊는 현상). 따라서 ct==0(true
    # 지지 밖 상단) 또는 cr==0(rest 잔상만) 인 빈은 투과시키고, 양쪽 원시>0 인 진짜
    # 경합 빈에서만 smt<smr 이면 경계로 확정한다 — 기존 "양쪽 0 통과" 규칙의 일반화.
    k = nbins
    for i in range(nbins - 1, -1, -1):
        if ct[i] == 0 or cr[i] == 0 or smt[i] >= smr[i]:
            k = i
        else:
            break
    if k == nbins:
        abort(f"[{ch}] 교차 경계 없음 — corroborated-true 가 최상단 빈에서도 비우세")
    crossing = edges[k]
    combined_sm, combined_peaks = smooth_and_peaks([a + b for a, b in zip(ct, cr)])
    valley = bimodal_valley(combined_sm, combined_peaks, edges)
    if valley is not None and valley["valley_score"] > crossing:
        theta, formula = valley["valley_score"], "max(crossing, bimodal_valley) = valley"
    elif valley is not None:
        theta, formula = crossing, "max(crossing, bimodal_valley) = crossing"
    else:
        theta, formula = crossing, "crossing (전체 분포 이봉 비유의)"
    return {"theta": round(theta, 6), "formula": formula,
            "crossing": {"bin": k, "value": round(crossing, 6),
                         "dominant_suffix_bins": nbins - k,
                         "note": ("전 구간 true-밀도 우세 — 경계=분포 하단"
                                  if k == 0 else "상단 우세 suffix 하단 경계")},
            "valley": valley,
            "subsets": {"n_true": len(true_s), "n_rest": len(rest_s)},
            "hist": {"bin_width": round(h, 8), "nbins": nbins,
                     "bin_edges": [round(e, 6) for e in edges],
                     "counts_true": ct, "counts_rest": cr,
                     "stats": params["stats"]},
            "_theta_raw": theta}


def derive_theta_hold(ch, rows, e3_theta):
    """§3-1: corroborated-true 분포의 하위 support 경계 + E-3 잡음 바닥 정합 병기."""
    require_finite([e3_theta], f"[{ch}] E-3 theta")
    true_s = [t[0] for t in rows if t[1]]
    hold = min(true_s)
    ch_min = min(t[0] for t in rows)
    return {"theta": round(hold, 6), "method": "corroborated-true 부분집합 정확 min",
            "channel_min": round(ch_min, 6),
            "e3_theta": e3_theta,
            "floor_consistent": bool(hold >= e3_theta and ch_min >= e3_theta),
            "note": "E-3 prune 가 r >= e3_theta 만 남겼으므로 channel_min >= e3_theta 여야 정합",
            "_theta_raw": hold}


def derive_theta_drift(tds, expected=None):
    """§3-3: TDS basis 분포 — 유의 이봉 valley, 아니면 Tukey 상단 울타리 Q3+1.5·IQR."""
    tds_counts = EXPECTED_TDS if expected is None else expected
    basis, excluded = [], 0
    for g in tds["groups"]:
        for p in g["pairs"]:
            reasons = p.get("excluded_reasons", [])
            if not isinstance(reasons, list) or any(not isinstance(r, str) or not r.strip() for r in reasons):
                abort("TDS excluded_reasons는 문자열 목록이어야 함")
            if reasons:
                excluded += 1
            else:
                basis.append(p["tds"])
    if len(basis) != tds_counts["basis"] or excluded != tds_counts["excluded"]:
        abort(f"TDS basis {len(basis)}/excluded {excluded} != "
              f"{tds_counts['basis']}/{tds_counts['excluded']}")
    params = fd_params(basis)
    if params is None:
        abort("TDS basis 퇴화 분포")
    lo, h, nbins = params["lo"], params["h"], params["nbins"]
    edges = [lo + i * h for i in range(nbins + 1)]
    counts = bin_counts(basis, lo, h, nbins)
    sm, peaks = smooth_and_peaks(counts)
    valley = bimodal_valley(sm, peaks, edges)
    xs = sorted(basis)
    q1, q3, _, upper = tukey_fences(xs)
    if valley is not None:
        theta, method = valley["valley_score"], "bimodal_valley (persistence 유의)"
    else:
        theta, method = upper, "tukey_upper_fence Q3+1.5*IQR (이봉 비유의)"
    return {"theta": round(theta, 6), "method": method,
            "basis_n": len(basis), "excluded_n": excluded,
            "valley": valley,
            "tukey": {"q1": round(q1, 6), "q3": round(q3, 6),
                      "upper_fence": round(upper, 6)},
            "dist": dist_summary(basis),
            "hist": {"bin_width": round(h, 8), "nbins": nbins,
                     "bin_edges": [round(e, 6) for e in edges], "counts": counts},
            "_theta_raw": theta}


def derive_theta_coherence(sci, expected_count=None):
    """§6-4: 채널별 SCI 분포 Tukey 하단 울타리 Q1−1.5·IQR — 위반 전량 표기(큐 생성 0)."""
    entity_count = EXPECTED_SCI_ENTITIES if expected_count is None else expected_count
    ents = sci["entities"]
    if len(ents) != entity_count:
        abort(f"SCI entities {len(ents)} != {entity_count}")
    identities = set()
    for entity in ents:
        ch, uri = entity["channel"], entity["entity_URI"]
        if (ch not in SCI_CHANNELS or not isinstance(uri, str) or not uri.strip()
                or (ch, uri) in identities or type(entity["n"]) is not int or entity["n"] < 2):
            abort("SCI 엔티티의 채널/신원/표본 수 계약 위반")
        require_finite([entity["sci"]], "SCI 엔티티")
        identities.add((ch, uri))
    out = {}
    for ch in SCI_CHANNELS:
        ch_ents = [e for e in ents if e["channel"] == ch]
        vals = sorted(e["sci"] for e in ch_ents)
        q1, q3, lower, _ = tukey_fences(vals)
        viol = sorted((e for e in ch_ents if e["sci"] < lower), key=lambda e: e["sci"])
        out[ch] = {"theta_coherence": round(lower, 6),
                   "method": "tukey_lower_fence Q1-1.5*IQR",
                   "q1": round(q1, 6), "q3": round(q3, 6), "n": len(vals),
                   "violations_n": len(viol),
                   "violations": [{"entity_URI": e["entity_URI"],
                                   "sci": round(e["sci"], 6), "n": e["n"]}
                                  for e in viol]}
    return out


# ── 결정론 채널 재검증(§3-2) / manifest 판정(§4) / drift 등재(§7-3)

def verify_deterministic(session, expected_channels=None):
    """§3-2: θ 부적용 — match_key 재계산 일치 + 타깃 라벨 검사. 재검증 경로 기록.
    결정론 채널 레지스트리에서 이 WG 의 candidate 채널(channels)에 실재하는
    채널만 검증한다 — WG 별 채널 구성 차이(예: agenda 무앵커 WG)를 데이터 구동으로
    흡수(하드코딩 채널 목록 없음 — 전 WG 공통, 실재 채널이 곧 검증 대상)."""
    channels = EXPECTED_CHANNELS if expected_channels is None else expected_channels
    registry = {
        "meeting": (CY_DET_MEETING, CY_DET_MEETING_BAD, CY_DET_MEETING_SAMPLES,
                    "a.match_key = m.canonicalMeetingNumber"),
        "agenda": (CY_DET_AGENDA, CY_DET_AGENDA_BAD, CY_DET_AGENDA_SAMPLES,
                   "a.match_key = 'RAN5#'+toString(ai.meetingNumber)"
                   "+'/AI '+toString(ai.agendaNumber)"),
        "cr": (CY_DET_CR, CY_DET_CR_BAD, CY_DET_CR_SAMPLES,
               "a.match_key = toUpper(c.tdocNumber)"),
    }
    specs = {ch: v for ch, v in registry.items() if ch in channels}
    out = {}
    for ch, (cy, cy_bad, cy_samples, formula) in specs.items():
        rec = session.run(cy).single(strict=True)
        n, ok = rec["n"], rec["ok"]
        if type(n) is not int or type(ok) is not int or not 0 <= ok <= n:
            abort(f"[{ch}] 결정론 n/ok 정수 범위 계약 위반")
        if n != channels[ch]:
            abort(f"[{ch}] 결정론 채널 카운트 {n} != {channels[ch]}")
        bad = session.run(cy_bad).single(strict=True)["bad"]
        if type(bad) is not int or bad < 0:
            abort(f"[{ch}] 비타깃 라벨 수는 0 이상 정수여야 함")
        entry = {"n": n, "match_key_ok": ok, "mismatch": n - ok,
                 "non_target_label": bad, "recomputation": formula}
        if n - ok > 0:
            entry["mismatch_samples"] = [dict(r) for r in session.run(cy_samples)]
            entry["note"] = "mismatch 정직 기록(ABORT 아님) — 표본 5건 부착"
        out[ch] = entry
    return out


def classify(ch, rows, th_a_raw, th_h_raw):
    """§4: r<θ_hold→retire / r<θ_approve→hold_band / 게이트 통과→promote /
    게이트 실패→hold_gate_fail. 판정은 미반올림 θ 사용(반올림 경계 오분류 방지)."""
    require_finite([th_a_raw, th_h_raw, *(t[0] for t in rows)], f"[{ch}] 분류 입력")
    if th_h_raw > th_a_raw:
        abort(f"[{ch}] theta_hold {th_h_raw} > theta_approve {th_a_raw} — 3분할 전제 위반")
    promote = hold_band = hold_gate_fail = retire = 0
    for t in rows:
        r, gate = t[0], t[1]
        if r < th_h_raw:
            retire += 1
        elif r < th_a_raw:
            hold_band += 1
        elif gate:
            promote += 1
        else:
            hold_gate_fail += 1
    return {"promote_candidates": promote, "hold_band": hold_band,
            "hold_gate_fail": hold_gate_fail,
            "hold_total": hold_band + hold_gate_fail,
            "retire_candidates": retire, "total": len(rows)}


def drift_review(tds, theta_drift_raw, expected=None):
    """§7-3: anchored ∩ 다중-변형 교집합 절 중 max pair TDS ≥ θ_drift 만 등재."""
    tds_counts = EXPECTED_TDS if expected is None else expected
    detail = tds["anchored_intersection"]["detail"]
    if len(detail) != tds_counts["intersection"]:
        abort(f"anchored_intersection detail {len(detail)} != {tds_counts['intersection']}")
    flagged, identities = [], set()
    for d in detail:
        sid = d["sectionId"]
        if not isinstance(sid, str) or not sid.strip() or sid in identities:
            abort("drift 검토 sectionId 신원 누락 또는 중복")
        identities.add(sid)
        vals = [t for g in d["groups"] for t in g["pair_tds"]]
        if not vals:
            continue
        require_finite(vals, "drift 검토 TDS")
        mx = max(vals)
        if mx >= theta_drift_raw:
            flagged.append({"sectionId": d["sectionId"],
                            "max_pair_tds": round(mx, 6),
                            "n_pairs": len(vals),
                            "n_pairs_ge_theta": sum(1 for v in vals
                                                    if v >= theta_drift_raw)})
    flagged.sort(key=lambda x: -x["max_pair_tds"])
    return flagged


def main():
    scope_contract.require_execution(globals())
    # Validate prerequisite records before opening a database session.
    e3 = json.loads(E3_THETA_PATH.read_text(encoding="utf-8"))
    tds = json.loads(TDS_STATS_PATH.read_text(encoding="utf-8"))
    sci = json.loads(SCI_STATS_PATH.read_text(encoding="utf-8"))
    try:
        expected = scope_contract.theta_expectations(WG, tds, sci)
    except (KeyError, TypeError, ValueError) as exc:
        abort(str(exc))
    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        with driver.session(default_access_mode=READ_ACCESS) as session:
            print("[1/8] pre-audit — 그래프/상태/채널 계약 대조")
            before = run_audit(session)
            gate_audit(before, expected)
            print(f"  nodes={before['nodes']:,} rels={before['rels']:,} "
                  f"anchors={before['anchors']:,} — 계약 일치")

            print("[2/8] 의미 3채널 candidate 엣지 전량 회수 + corroboration 계약")
            sem_rows, corro = {}, {}
            for ch in SEM_CHANNELS:
                rows = fetch_semantic(session, ch)
                if len(rows) != expected['channels'][ch]:
                    abort(f"[{ch}] 의미채널 엣지 {len(rows)} != {expected['channels'][ch]}")
                sem_rows[ch] = rows
                corro[ch] = corro_summary(ch, rows, expected["corroboration"])
                print(f"  [{ch}] edges={len(rows):,} gate_true={corro[ch]['gate_true']:,}")
            # section: cid 내 (relevance, 게이트) 균일성 실측 — E-3 cid-dedupe 선례 배경.
            # 판정 대상이 엣지 개별이므로 분포는 엣지 단위 채택, 균일성은 기록만.
            by_cid = {}
            for t in sem_rows["section"]:
                by_cid.setdefault(t[7], set()).add((t[0], t[1]))
            nonuniform = sum(1 for s in by_cid.values() if len(s) > 1)
            corro["section"]["cid_uniformity"] = {
                "n_cids": len(by_cid), "n_nonuniform_cids": nonuniform,
                "note": ("cid 내 (relevance, 게이트) 균일 — 엣지 단위 분포와 cid-dedupe "
                         "분포가 지지집합 동일" if nonuniform == 0
                         else "cid 내 비균일 존재 — 엣지 단위 분포 채택 근거")}
            print(f"  [section] cid={len(by_cid):,} 비균일 cid={nonuniform:,}")

            print("[3/8] θ_approve / θ_hold 도출 (§3-1, E-3 잡음 바닥 정합 병기)")
            th_approve, th_hold = {}, {}
            for ch in SEM_CHANNELS:
                e3_theta = e3["theta"][ch]["theta"]
                th_approve[ch] = derive_theta_approve(ch, sem_rows[ch])
                th_hold[ch] = derive_theta_hold(ch, sem_rows[ch], e3_theta)
                if not th_hold[ch]["floor_consistent"]:
                    abort(f"[{ch}] E-3 잡음 바닥 정합 실패 — prune 회귀 신호")
                print(f"  [{ch}] θ_approve={th_approve[ch]['theta']} "
                      f"({th_approve[ch]['formula']}) | θ_hold={th_hold[ch]['theta']} "
                      f"(e3={e3_theta})")

            print("[4/8] θ_drift 도출 (§3-3, TDS basis 실측 분포)")
            th_drift = derive_theta_drift(tds, expected["tds"])
            if th_drift["basis_n"] + th_drift["excluded_n"] != expected['tds']["pairs"]:
                abort(f"TDS 쌍 총합 {th_drift['basis_n'] + th_drift['excluded_n']} "
                      f"!= {expected['tds']['pairs']}")
            print(f"  θ_drift={th_drift['theta']} ({th_drift['method']}) "
                  f"basis={th_drift['basis_n']:,}")

            print("[5/8] θ_coherence 도출 (§6-4, SCI 채널별 Tukey 하단 울타리)")
            th_coh = derive_theta_coherence(sci, expected["sci_entities"])
            for ch in SCI_CHANNELS:
                print(f"  [{ch}] θ_coherence={th_coh[ch]['theta_coherence']} "
                      f"위반={th_coh[ch]['violations_n']:,}/{th_coh[ch]['n']:,}")

            print("[6/8] 결정론 채널 재검증 (§3-2, 실재 채널만)")
            det = verify_deterministic(session, expected["channels"])
            for ch, d in det.items():
                print(f"  [{ch}] n={d['n']:,} match_key_ok={d['match_key_ok']:,} "
                      f"mismatch={d['mismatch']:,} 비타깃={d['non_target_label']:,}")

            print("[7/8] manifest 판정 (§4 게이트형) + drift 등재 + tier 전수")
            manifest_sem = {}
            for ch in SEM_CHANNELS:
                manifest_sem[ch] = classify(ch, sem_rows[ch],
                                            th_approve[ch]["_theta_raw"],
                                            th_hold[ch]["_theta_raw"])
                m = manifest_sem[ch]
                print(f"  [{ch}] promote={m['promote_candidates']:,} "
                      f"hold={m['hold_total']:,} (band {m['hold_band']:,} / "
                      f"gate_fail {m['hold_gate_fail']:,}) retire={m['retire_candidates']:,}")
            flagged = drift_review(tds, th_drift["_theta_raw"], expected["tds"])
            print(f"  drift 등재 절={len(flagged):,}/{expected['tds']['intersection']}")
            tiers = grouped_counts(session, CY_TIERS, "tier")
            if sum(tiers.values()) != before["anchors"]:
                abort("source_tier 분해 합계와 ANCHORS 모집단 불일치")
            if tiers.get("official", 0) > 0:
                abort(f"source_tier official {tiers['official']} > 0 — 불변식 위반")
            informal_n = tiers.get("informal", 0)
            print(f"  tier 전수={tiers} informal={informal_n}")

            print("[8/8] post-audit(부작용 0) + JSON 기록")
            after = run_audit(session)
            if after != before:
                abort(f"post-audit 불일치 — 읽기 전용 위반: {after} != {before}")
    finally:
        driver.close()


    theta = {"approve": th_approve, "hold": th_hold,
             "drift": th_drift, "coherence": th_coh}
    for d in (*th_approve.values(), *th_hold.values(), th_drift):
        d.pop("_theta_raw", None)

    result = {
        "run_ts": datetime.now(timezone.utc).isoformat(),
        "spec": "docs/tsg/RAN/email/RAN5/phase-4/design-spec/anchor_health_spec.md §3·§4·§6-4·§7-3",
        "audit": {"before": before, "after": after, "identical": after == before},
        "inputs": {
            "tds_stats": str(TDS_STATS_PATH.relative_to(_ROOT)),
            "sci_stats": str(SCI_STATS_PATH.relative_to(_ROOT)),
            "e3_theta": str(E3_THETA_PATH.relative_to(_ROOT)),
            "tds_pairs": expected['tds'],
            "sci_entities": expected['sci_entities'],
        },
        "theta": theta,
        "corroboration": corro,
        "manifest": {
            "semantic": manifest_sem,
            "deterministic": det,
            "source_tier": {**tiers,
                            "informal_note": ("§4-3 informal 승격 예외 = vacuous"
                                              f"(실측 {informal_n})" if informal_n == 0
                                              else "§4-3 예외 3규칙 적용 대상 존재")},
            "sci_violations": {ch: th_coh[ch]["violations_n"] for ch in SCI_CHANNELS},
            "sci_violations_note": "표기만 — 정적 1회 산출이므로 보정 큐 생성 금지(§6-4)",
            "drift_review_sections": {"theta_drift": th_drift["theta"],
                                      "n_flagged": len(flagged),
                                      "sections": flagged},
            "state_writes": 0,
            "qdrant_writes": 0,
            "note": ("would-be 전이 리포트 — θ-기반 자동 상태 전이는 결정 영역 ⑤ 이연"
                     "(phase-1 spec §7.2-4 (iii)). 엣지 전량 열거는 비저장 — θ+게이트 "
                     "규칙으로 결정론 재현 가능"),
        },
        "known_limitation": ("§4-1: 스칼라 가중합 candidate_score 기각 — 가중치 학습 "
                             "라벨 부재. 게이트형(연속 relevance + corroboration "
                             "boolean)으로 대체"),
    }
    write_json_atomic(OUT_PATH, result)
    print(f"  기록 → {OUT_PATH.relative_to(_ROOT)}")
    print("S3_SCRIPT5_DONE")


if __name__ == "__main__":
    main()
