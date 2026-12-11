#!/usr/bin/env python3
"""02_validate_direct_channel_cq.py — E-5 S6 직접-질문→E 채널 CQ blocking 게이트 (CQ-5.8~5.12).

Spec: docs/tsg/RAN/email/RAN1/phase-5/design-spec/direct_query_channel_spec.md §9 (binding).
계승: 01_validate_injection_cq.py(S1 S4 게이트) 구조 — importlib 재사용·라이브 실측·100% PASS 게이트.

원칙:
  - LLM chat 호출 0. 임베딩 1회/질문은 로컬 인코더(CLAUDE.md §1.2 — 외부 임베딩 API 금지).
  - 모든 verdict = 라이브 Qdrant(6333) 실측 + 매니페스트 계약 + deliberation_context.py 실행 산물.
  - θ_E null p99 은 도출 스크립트를 재사용하지 않고 **독립 재구현**(raw Qdrant scroll + numpy)으로
    재계산 → 순환논증 회피(파이프라인 코드 신뢰 아님, 데이터에서 재유도).
  - S1 S4 CQ-5.1~5.7 은 불변·불간섭(additive 게이트). E⊥D: 본 게이트는 Neo4j 를 요구하지 않는다
    (직접 채널은 D 미경유 — CQ-5.10 은 D 미가용 상황에서도 채널 생존을 실측으로 입증).
  - 100% PASS 아니면 exit 1(§9 게이트: 채널 활성화 완료 차단). 결과 = 기계판독 JSON.

각 cq_5_N() → {"actual", "expected", "pass", "detail"}.
θ_E·limit_cap·EX 검증치 = 선행 단계 실측 계약(임계값 아님) — s6_direct_channel_manifest.json 로드.
"""
from __future__ import annotations

import ast
import importlib.util
import inspect
import json
import os
import sys
import urllib.request
from pathlib import Path

import numpy as np

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
PIPELINE = PROJECT_ROOT / "scripts/capability/answer/answer_pipeline"
RESULTS_DIR = PROJECT_ROOT / "logs/tsg/RAN/email/RAN1/phase-5"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# 로컬 원문 검토 대기는 credentials·모델·DB 사용 코드 import보다 먼저 판별한다.
PROBES = RESULTS_DIR / "verification/direct_channel_probes.json"
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/email/common/phase-5"))
from prepare_direct_channel_probes import Refused, ReviewPending, read_probes  # noqa: E402
try:
    _PROBES = read_probes(PROJECT_ROOT)
except Refused as exc:
    if __name__ == "__main__":
        print(json.dumps({"status": "local_review_pending" if isinstance(exc, ReviewPending) else "refused",
                          "detail": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
    raise

os.environ["SPECTRA_EMAIL_WG"] = "1"  # per-WG 라우팅: dc 로드 전 강제(포트/컬렉션 자동 정합)
sys.path.insert(0, str(PIPELINE))
dc = _load_module("deliberation_context", PIPELINE / "deliberation_context.py")
import board_semantic_probe as bsp  # noqa: E402 — path 준비 후 import(로컬 임베딩 경로)

# 선행 단계 실측 계약(임계값 아님): S6 매니페스트 + D-side S3 매니페스트 + verbatim 프로브.
S6_MANIFEST = RESULTS_DIR / "s6_direct_channel_manifest.json"
D_MANIFEST = RESULTS_DIR / "s3_injection_manifest.json"
_S6 = json.loads(S6_MANIFEST.read_text(encoding="utf-8"))
_MAND = json.loads(D_MANIFEST.read_text(encoding="utf-8"))

THETA_E = _S6["theta_E"]["value"]                                  # answer-agnostic null p99
LIMIT_CAP = _S6["limit_cap"]["value"]                             # D-side global_topk_p99 재사용
NULL_N = _S6["theta_E"]["null_distribution"]["n_sample_chunks"]   # null 표본 크기(방법론 파라미터)
EXAMPLES = {ex["name"]: ex for ex in _S6["verification_answer_agnostic"]["examples"]}
PROBE_Q = {ex["name"]: ex["question"] for ex in _PROBES["examples"]}
PROBE_ANS = {ex["name"]: ex["answer_chunkId"] for ex in _PROBES["examples"]}

# 재현성 허용오차(마이크로 float drift 흡수, 방법론 오류는 검출).
_TOL_THETA = 1e-3      # p99 재계산 vs 매니페스트: 0.18% — 잘못된 θ(>>1e-3)는 FAIL, API float 잡음은 통과
_TOL_SCORE = 1e-3      # 정답 코사인 재측정 vs 매니페스트
_TOL_RANK = 5          # tie-break 잡음 흡수
_FPR_BOUND = 0.01    # 계약의 관측 표본 FPR 상한 1%
_SCROLL_PAGE = 1000    # scroll 배치 크기(임계 아님 — 결과는 페이지 크기에 불변)


# ------------------------------------------------- 독립 Qdrant 재구현(도출 코드 미재사용)
def _qpost(path: str, body: dict, timeout: float = 90.0) -> dict:
    req = urllib.request.Request(
        dc.QDRANT + path, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    if (a.ndim != 1 or b.ndim != 1 or not a.size or a.shape != b.shape
            or not np.isfinite(a).all() or not np.isfinite(b).all()):
        raise ValueError("직접 채널 벡터는 같은 차원의 유한 숫자 배열이어야 합니다")
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    denominator = na * nb
    if not np.isfinite(denominator) or denominator <= 0:
        raise ValueError("직접 채널 벡터의 norm은 유한 양수여야 합니다")
    score = float(np.dot(a, b) / denominator)
    if not np.isfinite(score):
        raise ValueError("직접 채널 코사인은 유한 숫자여야 합니다")
    return score


def _null_scroll(exclude_ids: set[str], n: int):
    """결정적 scroll(포인트 id 순, RNG 무관)로 non-answer 청크 벡터+chunkId 표본 수집.

    도출 스크립트 null_sample_vectors 를 import 하지 않고 독립 재구현 → 순환논증 회피.
    chunkId 도 함께 수집해 정답 제외(§4.2)를 실측 검증.
    """
    vecs, cids, offset = [], [], None
    while len(vecs) < n:
        body = {"limit": _SCROLL_PAGE, "with_payload": ["chunkId"], "with_vector": True}
        if offset is not None:
            body["offset"] = offset
        res = _qpost(f"/collections/{dc.EMAIL_COLL}/points/scroll", body).get("result", {})
        pts = res.get("points", [])
        if not pts:
            break
        for p in pts:
            cid = p.get("payload", {}).get("chunkId")
            if cid in exclude_ids:
                continue
            vecs.append(np.asarray(p["vector"], dtype=np.float64))
            cids.append(cid)
            if len(vecs) >= n:
                break
        offset = res.get("next_page_offset")
        if offset is None:
            break
    return vecs, cids


def _empty_v3() -> dict:
    """D 엔티티 0 → hard/easy 조기 [](Neo4j 미접속). 직접 채널만 산출(E⊥D 관찰창)."""
    return {"v3_catalog_enum": {"section_enums": [], "capability_enums": []}}


def _fabricated_v3() -> dict:
    """존재하지 않는 D tdoc(hard 조인 키) + spec(easy 조인 키) → 두 D-side 티어 모두 Neo4j 시도.

    death-port 하에서 hard(tdocs)·easy(specs) 양쪽이 실제로 연결을 시도해야 D-side 전면 degrade 를
    검증할 수 있다(spec 부재 시 easy 는 무대상 [] 로 조기반환하여 연결을 안 건드림 — 무의미한 테스트).
    템플릿 dead-port 테스트도 tdocs∧specs 를 함께 준다(양 티어 자극)."""
    return {"v3_catalog_enum": {"section_enums": [],
                                "capability_enums": [{"spec": "TS 38.331"}]},
            "_fixtures": {"tdocs": [{"tdocNumber": "R1-0000000-NONEXIST-E5S6"}]}}


def _quality(rank, cap) -> str:
    """도출 스크립트(01_direct_channel_theta.py)와 동일 규칙 재적용 — 라벨 재계산 검증용."""
    if rank is None:
        return "unresolved"
    return "marginal" if rank >= (2 * cap) // 3 else "clean"


def _direct_ranks(question: str):
    """build_deliberation_context(빈 v3, question) → _deliberation_direct 레코드(순위 포함).

    빈 v3 → hard/easy 조기 반환(Neo4j 미요구), 직접 채널만 실측(E⊥D)."""
    build = dc.build_deliberation_context(_empty_v3(), question_text=question)
    direct = build["_deliberation_direct"]
    meta = build["_deliberation_meta"].get("direct", {})
    return direct, meta, build


# ---------------------------------------------------------------- CQ-5.8
def cq_5_8() -> dict:
    """θ_E floor property(§4, answer-agnostic): null(질문×무작위 non-answer 청크) 독립 재계산 시
    p99 == 매니페스트 θ_E(허용오차 내) ∧ 정답 청크 null 표본 제외 ∧ FPR≤1% 성립."""
    answer_ids = set(PROBE_ANS.values())
    q_vecs = {name: np.asarray(bsp.embed(q, dc.EMAIL_COLL), dtype=np.float64) for name, q in PROBE_Q.items()}

    sample_vecs, sample_cids = _null_scroll(answer_ids, NULL_N)
    pooled = []
    for qv in q_vecs.values():
        pooled.extend(_cosine(qv, s) for s in sample_vecs)
    arr = np.asarray(pooled)
    recomputed_p99 = round(float(np.percentile(arr, 99)), 6)

    theta_delta = abs(recomputed_p99 - THETA_E)
    within_tol = theta_delta <= _TOL_THETA
    answers_excluded = not (answer_ids & set(sample_cids))   # 정답 id 가 표본에 부재(§4.2)
    fpr = float(np.mean(arr >= THETA_E))                     # 고정 표본의 θ_E 이상 점수 비율
    fpr_ok = fpr <= _FPR_BOUND
    ok = within_tol and answers_excluded and fpr_ok and len(sample_vecs) == NULL_N
    return {
        "actual": {"recomputed_null_p99": recomputed_p99, "manifest_theta_E": THETA_E,
                   "abs_delta": round(theta_delta, 8), "within_tol": within_tol,
                   "answers_excluded_from_null": answers_excluded, "fpr_at_theta_E": round(fpr, 6),
                   "fpr_le_1pct": fpr_ok, "n_sample_chunks": len(sample_vecs),
                   "n_pooled_cosines": len(pooled)},
        "expected": f"독립 재계산 null p99 == 매니페스트 θ_E(±{_TOL_THETA}) ∧ 정답 청크 null 제외 ∧ "
                    f"FPR≤{_FPR_BOUND} ∧ 표본 {NULL_N}건",
        "pass": ok,
        "detail": {"note": "도출 스크립트 미재사용 — raw Qdrant scroll(포인트 id 순, RNG 무관)+numpy 로 "
                           "θ_E 를 데이터에서 재유도(순환논증 회피). 정답 2건은 null 표본에서 제외(도출 오염 0).",
                   "null_stats_manifest": _S6["theta_E"]["null_distribution"]},
    }


# ---------------------------------------------------------------- CQ-5.9
def cq_5_9() -> dict:
    """code-neutrality + manifest-loaded(§4.3·§5.3): 채널 코드에 (0,1) float 임계 리터럴 부재(AST)
    ∧ θ_E·limit_cap 이 s6 매니페스트에서 로드 ∧ limit_cap == D-side global_topk_p99(임의값 신설 X)."""
    src = (PIPELINE / "deliberation_context.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    open_interval = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, float) and not isinstance(node.value, bool):
            if 0.0 < node.value < 1.0:
                open_interval.append({"value": node.value, "lineno": getattr(node, "lineno", None)})
    ast_clean = len(open_interval) == 0

    s6p = dc._load_s6_params()                                # 파이프라인 로더 실행
    loaded_ok = (s6p["theta_E"] == THETA_E and s6p["limit_cap"] == LIMIT_CAP)
    provenance_ok = LIMIT_CAP == _MAND["hard"]["global_topk_p99"]   # D-side 재사용(§5.1)
    ok = ast_clean and loaded_ok and provenance_ok
    return {
        "actual": {"code_float_literals_in_(0,1)": open_interval,
                   "loaded_theta_E": s6p["theta_E"], "loaded_limit_cap": s6p["limit_cap"],
                   "manifest_theta_E": THETA_E, "manifest_limit_cap": LIMIT_CAP,
                   "limit_cap==D_global_topk_p99": provenance_ok},
        "expected": "채널 코드 (0,1) float 리터럴 0건(AST) ∧ _load_s6_params()==매니페스트(θ_E·limit_cap) ∧ "
                    "limit_cap == s3_injection_manifest hard.global_topk_p99",
        "pass": ok,
        "detail": {"note": "0.0/1.0 경계·round(...,6) 정수는 정당(개구간 (0,1) 아님); θ_E 같은 float "
                           "코드 상수화 시 검출. limit_cap 은 D-side p99 재사용 — 별도 임의값 신설 0.",
                   "d_global_topk_p99": _MAND["hard"]["global_topk_p99"]},
    }


# ---------------------------------------------------------------- CQ-5.10
def cq_5_10() -> dict:
    """E⊥D 보존(§2): 직접 채널 경로에 Neo4j/Cypher/D-엔티티 traversal 0(정적 AST) ∧ ran1_email_chunks
    만 read ∧ 그래프 write 0 ∧ D 미가용(빈 v3·죽은 포트)에서도 채널 생존(D-독립 회수 실측)."""
    # (A) 정적: _direct_email_probe 소스 AST — D-머신러리 식별자/Cypher 문법 부재(docstring 산문 제외)
    fn_src = inspect.getsource(dc._direct_email_probe)
    fn_tree = ast.parse(fn_src)
    idents, str_consts = set(), []
    for node in ast.walk(fn_tree):
        if isinstance(node, ast.Name):
            idents.add(node.id.lower())
        elif isinstance(node, ast.Attribute):
            idents.add(node.attr.lower())
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            str_consts.append(node.value.lower())
    forbidden_idents = {"graphdatabase", "driver", "session", "neo4j", "merge", "cypher"}
    d_idents = sorted(forbidden_idents & idents)              # 실제 코드 식별자 사용(산문 아님)
    cypher_syntax = ["bolt://", "-[", "]->", "match (", "merge (", "create ("]  # 산문에 안 나오는 Cypher
    d_syntax = sorted({t for s in str_consts for t in cypher_syntax if t in s})
    reads_email = ("points/query" in " ".join(str_consts) and "EMAIL_COLL" in fn_src)
    static_ok = (not d_idents) and (not d_syntax) and reads_email

    # (B) 런타임 D-독립: 빈 v3(D 엔티티 0) → hard/easy 조기 [] , 직접 채널만 산출(Neo4j 미접속)
    direct_e, _, b_empty = _direct_ranks(PROBE_Q["EX2"])
    empty_direct_ok = isinstance(direct_e, list) and len(direct_e) > 0
    empty_hard_easy = (b_empty["_deliberation_context"] == [] and b_empty["_deliberation_threads"] == [])

    # (C) 런타임 D-장애 격리: 죽은 포트 Neo4j + 가공 D 엔티티 → hard/easy unavailable, 직접 채널 생존
    orig_uri = dc.NEO4J_URI
    dc.NEO4J_URI = "bolt://localhost:9"
    try:
        b_down = dc.build_deliberation_context(_fabricated_v3(), question_text=PROBE_Q["EX2"])
    finally:
        dc.NEO4J_URI = orig_uri
    dd, hb, eb = (b_down["_deliberation_direct"], b_down["_deliberation_context"],
                  b_down["_deliberation_threads"])
    down_direct_ok = isinstance(dd, list) and len(dd) > 0
    down_dside_unavail = (isinstance(hb, dict) and hb.get("status") == "unavailable"
                          and isinstance(eb, dict) and eb.get("status") == "unavailable")
    provenance_e_perp_d = all("E⊥D" in str(r.get("provenance", "")) for r in direct_e)
    ok = (static_ok and empty_direct_ok and empty_hard_easy and down_direct_ok
          and down_dside_unavail and provenance_e_perp_d)
    return {
        "actual": {"probe_d_identifiers": d_idents, "probe_cypher_syntax": d_syntax,
                   "reads_email_collection_only": reads_email,
                   "empty_v3_direct_nonempty": empty_direct_ok, "empty_v3_hard_easy_[]": empty_hard_easy,
                   "neo4j_down_direct_survives": down_direct_ok,
                   "neo4j_down_Dside_unavailable": down_dside_unavail,
                   "records_declare_E_perp_D": provenance_e_perp_d},
        "expected": "직접 채널 소스에 Neo4j/Cypher 식별·문법 0 ∧ ran1_email_chunks만 read ∧ D 엔티티 0(빈 v3) "
                    "→ 직접 채널 산출·hard/easy [] ∧ Neo4j 죽은 포트 → 직접 채널 생존·D-side unavailable",
        "pass": ok,
        "detail": {"note": "직접 채널은 build 진입 최상단에서 D 로드/조인 전에 산출(구조적 D 독립). "
                           "질문→Qdrant 벡터검색이 Neo4j 가용성과 무관하게 성립 = E의 D-독립성 입증(§2.2).",
                   "empty_v3_direct_n": len(direct_e), "neo4j_down_meta_error": b_down["_deliberation_meta"].get("error")},
    }


# ---------------------------------------------------------------- CQ-5.11
def cq_5_11() -> dict:
    """검증(§7, EX2 clean/EX1 marginal): 두 예시 정답 청크가 _deliberation_direct 멤버 ∧ rank≤cap ∧
    ≥θ_E(resolvable) ∧ 품질 라벨 매니페스트 일치 ∧ 두 라벨 상이(과대주장 0 — 균질 '해결' 금지)."""
    per_ex = {}
    for name in ("EX2", "EX1"):
        ans = PROBE_ANS[name]
        exp = EXAMPLES[name]
        direct, _meta, _b = _direct_ranks(PROBE_Q[name])
        cids = [r["direct_chunkId"] for r in direct]
        rank = next((i + 1 for i, c in enumerate(cids) if c == ans), None)
        member = rank is not None
        score = direct[rank - 1]["score"] if member else None
        clears = member and score >= THETA_E
        within_cap = member and rank <= LIMIT_CAP
        resolvable = bool(clears and within_cap)
        recomputed_quality = _quality(rank if resolvable else None, LIMIT_CAP)
        quality_match = recomputed_quality == exp["resolution_quality"]
        rank_close = member and abs(rank - exp["answer_rank_in_deep_search"]) <= _TOL_RANK
        score_close = member and abs(score - exp["answer_cosine"]) <= _TOL_SCORE
        per_ex[name] = {
            "answer_chunkId": ans, "member": member, "measured_rank": rank,
            "manifest_rank": exp["answer_rank_in_deep_search"], "rank_close": rank_close,
            "measured_score": round(score, 6) if member else None,
            "manifest_cosine": exp["answer_cosine"], "score_close": score_close,
            "resolvable": resolvable, "manifest_resolvable": exp["resolvable_by_channel"],
            "recomputed_quality": recomputed_quality, "manifest_quality": exp["resolution_quality"],
            "quality_match": quality_match, "injected_n": len(direct),
            "pass": bool(member and resolvable and quality_match and rank_close and score_close
                         and exp["resolvable_by_channel"]),
        }
    labels_distinct = (per_ex["EX2"]["recomputed_quality"] == "clean"
                       and per_ex["EX1"]["recomputed_quality"] == "marginal")   # 균질화 금지(§7.4)
    ok = all(v["pass"] for v in per_ex.values()) and labels_distinct
    return {
        "actual": {"EX2": {k: per_ex["EX2"][k] for k in ("member", "measured_rank", "resolvable", "recomputed_quality", "quality_match")},
                   "EX1": {k: per_ex["EX1"][k] for k in ("member", "measured_rank", "resolvable", "recomputed_quality", "quality_match")},
                   "labels_distinct_no_homogenize": labels_distinct},
        "expected": "EX2 정답 clean · EX1 정답 marginal — 둘 다 _deliberation_direct 멤버·"
                    "resolvable, 품질 라벨 매니페스트 일치, EX2≠EX1(과대주장 0)",
        "pass": ok,
        "detail": {"per_example": per_ex, "theta_E": THETA_E, "limit_cap": LIMIT_CAP,
                   "note": "'resolvable' = 정답 청크가 주입 집합(상위 limit_cap)에 존재 = 질문에서 직접 도달 가능. "
                           "LLM 합성이 정답을 산출하는지는 별개(§7 미보증). EX1 한계성 은폐 금지(§0.8)."},
    }


# ---------------------------------------------------------------- CQ-5.12
def cq_5_12() -> dict:
    """§1.2 불변 + degrade(§3.1·§10): 질문당 임베딩 1회·chat 0 ∧ 빈질문/인코더불가/Qdrant다운/매니페스트부재
    → _deliberation_direct=[] degrade(크래시·허구 E 0)."""
    # (A) 임베딩 1회/질문 — bsp.embed 카운트(캐시 무관, 호출 자체 계수)
    orig_embed = bsp.embed
    calls = []

    def _counting(q, *a, **k):
        calls.append(q)
        return orig_embed(q, *a, **k)
    bsp.embed = _counting
    try:
        dc.build_deliberation_context(_empty_v3(), question_text=PROBE_Q["EX2"])
    finally:
        bsp.embed = orig_embed
    embed_once = len(calls) == 1

    # chat 0 — 직접 채널 소스에 chat/completions 호출 부재(정적)
    fn_src = inspect.getsource(dc._direct_email_probe)
    fn_idents = {n.attr.lower() for n in ast.walk(ast.parse(fn_src)) if isinstance(n, ast.Attribute)}
    chat_free = not ({"chat", "completions", "completion", "generate"} & fn_idents) and "embed" in fn_idents

    # (B) 빈 질문 → 채널 비활성(inactive), []
    b_empty_q = dc.build_deliberation_context(_empty_v3(), question_text="")
    empty_q_ok = (b_empty_q["_deliberation_direct"] == []
                  and b_empty_q["_deliberation_meta"].get("direct", {}).get("status") == "inactive")

    # (C) 임베딩 불가(인코더가 거부/실패) → unavailable, [] — 크래시 0·허구 E 0
    #     임베딩은 로컬 전용이라 「키 부재」라는 자격 조건이 없다. 같은 성질의
    #     트리거는 인코더가 서지 못하는 경우이고, 그때도 degrade 여야 한다.
    orig_embed_c = bsp.embed

    def _raising(_q, *_a, **_k):
        raise RuntimeError("local encoder unavailable(probe)")
    bsp.embed = _raising
    try:
        b_noembed = dc.build_deliberation_context(_empty_v3(), question_text=PROBE_Q["EX2"])
    finally:
        bsp.embed = orig_embed_c
    dm = b_noembed["_deliberation_meta"].get("direct", {})
    embed_unavail_ok = (b_noembed["_deliberation_direct"] == [] and dm.get("status") == "unavailable"
                        and "embed failed" in str(dm.get("reason", "")))

    # (D) Qdrant 미가용(죽은 포트) → unavailable, []
    orig_q = dc.QDRANT
    dc.QDRANT = "http://localhost:1"
    try:
        b_qdown = dc.build_deliberation_context(_empty_v3(), question_text=PROBE_Q["EX2"])
    finally:
        dc.QDRANT = orig_q
    dmq = b_qdown["_deliberation_meta"].get("direct", {})
    qdown_ok = b_qdown["_deliberation_direct"] == [] and dmq.get("status") == "unavailable"

    # (E) s6 매니페스트 부재/파손 → 채널 비활성(허구 θ 금지), []
    orig_man = dc._S6_MANIFEST
    dc._S6_MANIFEST = RESULTS_DIR / "__nonexistent_s6_manifest_e5s6__.json"
    try:
        b_noman = dc.build_deliberation_context(_empty_v3(), question_text=PROBE_Q["EX2"])
    finally:
        dc._S6_MANIFEST = orig_man
    dmm = b_noman["_deliberation_meta"].get("direct", {})
    noman_ok = b_noman["_deliberation_direct"] == [] and dmm.get("status") == "unavailable"

    ok = (embed_once and chat_free and empty_q_ok and embed_unavail_ok and qdown_ok and noman_ok)
    return {
        "actual": {"embed_calls_per_question": len(calls), "chat_free": chat_free,
                   "empty_question_inactive_[]": empty_q_ok, "embed_unavailable_[]": embed_unavail_ok,
                   "qdrant_down_unavailable_[]": qdown_ok, "manifest_missing_unavailable_[]": noman_ok},
        "expected": "임베딩 1회/질문·chat 0 ∧ 빈질문→inactive [] ∧ 인코더불가/Qdrant다운/매니페스트부재 → "
                    "unavailable [] (크래시 0, 허구 청크 0)",
        "pass": ok,
        "detail": {"note": "모든 degrade 경로가 빈 배열 + unavailable/inactive 라벨만 반환(정답·청크 위조 0, §10.3). "
                           "임베딩은 로컬 인코더만(chat 합성 0).",
                   "embed_unavail_reason": str(dm.get("reason", ""))[:80], "qdown_reason": str(dmq.get("reason", ""))[:80]},
    }


QUESTIONS = [
    ("CQ-5.8", "θ_E floor property(answer-agnostic)",
     "null(질문×무작위 non-answer 청크) 독립 재계산 p99 == 매니페스트 θ_E이고, 정답 청크가 null 표본에서 제외되며 FPR≤1%인가?"),
    ("CQ-5.9", "code-neutrality + manifest-loaded",
     "채널 코드에 (0,1) float 임계 리터럴이 부재(AST)하고 θ_E·limit_cap이 s6 매니페스트에서 로드되는가?"),
    ("CQ-5.10", "E⊥D 보존",
     "직접 채널 경로가 Neo4j/Cypher/D-엔티티를 경유하지 않고 ran1_email_chunks만 read하며, D 미가용에서도 채널이 생존하는가?"),
    ("CQ-5.11", "검증(EX2 clean/EX1 marginal)",
     "EX2 정답이 주입 집합 상위(clean)·EX1 정답이 주입 집합 하위(marginal)로 실측되고 품질 라벨이 매니페스트와 일치하는가?"),
    ("CQ-5.12", "§1.2 불변 + degrade",
     "질문당 임베딩 1회·chat 0이고 빈질문/인코더불가/Qdrant다운/매니페스트부재 시 _deliberation_direct=[] degrade(크래시 0)인가?"),
]


def main() -> int:
    verdicts = {
        "CQ-5.8": cq_5_8(),
        "CQ-5.9": cq_5_9(),
        "CQ-5.10": cq_5_10(),
        "CQ-5.11": cq_5_11(),
        "CQ-5.12": cq_5_12(),
    }

    q_by_id = {qid: (cat, q) for qid, cat, q in QUESTIONS}
    all_pass = all(v["pass"] for v in verdicts.values())
    print("=" * 78)
    print("E-5 S6 — 직접-질문→E 채널 CQ blocking 게이트 (CQ-5.8~5.12)")
    print("=" * 78)
    for qid in [q[0] for q in QUESTIONS]:
        v = verdicts[qid]
        mark = "✅ PASS" if v["pass"] else "❌ FAIL"
        print(f"\n{mark}  {qid} — {q_by_id[qid][0]}")
        print(f"    기대: {v['expected']}")
        print(f"    실측: {json.dumps(v['actual'], ensure_ascii=False)}")
    print("\n" + "=" * 78)
    print(f"게이트: {'✅ 100% PASS' if all_pass else '❌ FAIL — 채널 활성화 차단'} "
          f"({sum(v['pass'] for v in verdicts.values())}/{len(verdicts)})")
    print("=" * 78)

    out = {
        "metadata": {
            "phase": "E-5 S6",
            "spec": "docs/tsg/RAN/email/RAN1/phase-5/design-spec/direct_query_channel_spec.md §9",
            "gate_100pct": all_pass,
            "passed": sum(v["pass"] for v in verdicts.values()),
            "total": len(verdicts),
            "theta_E_contract": THETA_E,
            "limit_cap_contract": LIMIT_CAP,
            "null_sample_contract": NULL_N,
            "examples_contract": {name: {"rank": ex["answer_rank_in_deep_search"],
                                         "quality": ex["resolution_quality"]}
                                  for name, ex in EXAMPLES.items()},
            "verification": "라이브 Qdrant(6333) + 로컬 임베딩(§1.2) + deliberation_context.py "
                            "실행 산물; Neo4j 미요구(E⊥D — 직접 채널 D 미경유); LLM chat verdict 0.",
            "e_perp_d": "본 게이트는 D(Neo4j)를 요구하지 않으며, CQ-5.10 은 D 미가용에서도 채널 생존을 실측.",
        },
        "results": verdicts,
        "questions": [{"id": q[0], "category": q[1], "question": q[2]} for q in QUESTIONS],
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "cq_direct_channel_results.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
