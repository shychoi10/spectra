"""이메일 후보 앵커의 분포·유사도·bootstrap 통계 공통 함수.

Spec: 각 WG phase-3/design-spec/hard_anchor_spec.md §3의 θ 도출.
Ontology: candidate ANCHORS의 relevance_score. 관계 조회·삭제 정책은 WG 단계에서 결정한다.
Cycle: 점수 분포와 저장 벡터 대조 표본으로 임계값의 통계 근거를 계산한다.
배경: 같은 수학 연산과 유한값 검사를 공유하고 WG별 표본·채널·가지치기 범위는 유지한다.
사용: 각 WG phase-3/neo4j/02_derive_theta_prune.py에서 호출한다.
LLM 호출: 없음. 파일·DB·네트워크 접근 없이 전달된 값만 계산한다.
"""
from __future__ import annotations

import math


def percentile(sorted_vals, q: float):
    """선형 보간 백분위(정렬 입력 전제)."""
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f))


def fd_histogram(scores, *, percentile):
    """Freedman-Diaconis 빈폭 히스토그램."""
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in scores):
        raise ValueError("channel scores must be finite numbers")
    xs = sorted(scores)
    if not xs:
        raise ValueError("channel score distribution is empty")
    n = len(xs)
    q1, q3 = percentile(xs, 0.25), percentile(xs, 0.75)
    iqr = q3 - q1
    lo, hi = xs[0], xs[-1]
    h = 2 * iqr / (n ** (1 / 3)) if iqr > 0 else 0.0
    if h <= 0 or hi <= lo:  # 퇴화 분포 방어
        return {"bin_edges": [lo, hi], "counts": [n], "bin_width": 0.0,
                "stats": {"n": n, "min": lo, "max": hi, "median": percentile(xs, 0.5)}}
    nbins = max(1, math.ceil((hi - lo) / h))
    counts = [0] * nbins
    for x in xs:
        counts[min(int((x - lo) / h), nbins - 1)] += 1
    edges = [lo + i * h for i in range(nbins + 1)]
    return {"bin_edges": [round(e, 6) for e in edges], "counts": counts,
            "bin_width": round(h, 8),
            "stats": {"n": n, "min": round(lo, 6), "max": round(hi, 6),
                      "median": round(percentile(xs, 0.5), 6),
                      "q1": round(q1, 6), "q3": round(q3, 6)}}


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
    """두 최고 봉우리 사이 최저점. 유의성 = 2봉 persistence > 3·sqrt(2봉 높이)
    (계수 잡음 3σ 기준 — 우연 봉우리 배제용 통계 관행이며 조정 가능 파라미터 아님)."""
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


def cosine(a, b):
    if not isinstance(a, (list, tuple)) or not isinstance(b, (list, tuple)) or not a or not b or len(a) != len(b):
        raise ValueError("cosine requires non-empty vectors of equal length")
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in (*a, *b)):
        raise ValueError("cosine requires finite numeric vector components")
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if not all(math.isfinite(x) for x in (dot, na, nb, na * nb)):
        raise ValueError("cosine vector arithmetic overflow")
    return dot / (na * nb) if na and nb else 0.0


def bootstrap_ci(vals, rng, *, n_boot, percentile):
    """p95의 bootstrap 95% CI(백분위법)."""
    boots = []
    n = len(vals)
    for _ in range(n_boot):
        rs = sorted(rng.choice(vals) for _ in range(n))
        boots.append(percentile(rs, 0.95))
    boots.sort()
    return [round(percentile(boots, 0.025), 6), round(percentile(boots, 0.975), 6)]
