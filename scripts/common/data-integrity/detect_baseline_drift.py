#!/usr/bin/env python3
"""CQ의 수치 기준과 현재 KG 측정값의 차이를 보고한다.

`cq_test_dataset.dq*_candidates.json`의 Cypher에서 마지막 WHERE가 숫자 비교식만
AND로 연결한 형태인지 확인한다. 해당 조건만 제거해 집계값을 다시 조회하고 기존
기준과 비교한다. 앞쪽 WHERE의 의미 필터는 유지하며, 이 형태로 해석할 수 없는
질의는 이유를 기록하고 미평가로 처리한다.

`evaluation`이 있는 CQ는 원래의 typed evaluator로 입력·참조 무결성도 검사한다.
측정 실패·기준 이탈·미평가가 있거나 평가한 기준이 0개이면 실패한다. 기준은
자동으로 바꾸지 않으며, 현재 결과를 검토한 담당자가 갱신 여부를 판단한다.

LLM 호출은 없다.
"""
from __future__ import annotations
import importlib.util
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "common" / "common"))
import axis  # noqa: E402

_SCRIPTS_COMMON = Path(__file__).resolve().parents[3] / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common.atomic_io import write_json_atomic

#: 이 스크립트가 도는 TSG. **사유**: CQ 데이터셋(logs/tsg/{TSG}/formal/…)이 아직 RAN 에만 있다.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)
PORTS = axis.http_ports(COVERED_TSGS)
PROJECT_ROOT = axis.PROJECT_ROOT

#: CQ 러너의 CANDIDATE_TIERS에서 검사 대상 데이터셋을 가져온다.
#: 데이터셋 종류가 추가될 때 별도 목록과 불일치하는 일을 방지한다.
_cq_spec = importlib.util.spec_from_file_location(
    "cq_run_all", PROJECT_ROOT / "scripts/common/cq/data-quality/run_all.py")
_cq = importlib.util.module_from_spec(_cq_spec)
_cq_spec.loader.exec_module(_cq)
CANDIDATE_SUFFIXES = tuple(suffix for _tier, suffix in _cq.CANDIDATE_TIERS)

WHERE_KW_RE = re.compile(r"\bWHERE\b", re.IGNORECASE)
RETURN_KW_RE = re.compile(r"\bRETURN\b", re.IGNORECASE)
AND_SPLIT_RE = re.compile(r"\bAND\b", re.IGNORECASE)
# gate 한 항: 집계 변수 vs 숫자 리터럴. 속성 접근(n.x)·함수(size(x))·문자열 비교는
# 의미 필터이므로 의도적으로 불매치 → skip 사유로 보고된다.
CONJUNCT_RE = re.compile(r"^\s*(\w+)\s*(>=|<=|<>|=|>|<)\s*(-?\d+(?:\.\d+)?)\s*$")

OPS = {
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
    "=": lambda a, b: a == b,
    "<>": lambda a, b: a != b,
}


def execute(port: int, cypher: str) -> tuple[dict | None, str | None]:
    """CQ 러너와 같은 응답 검증으로 단일 집계 행을 읽는다."""
    return _cq.execute_dict(port, cypher, timeout=60)


def parse_gate(cypher: str) -> tuple[str | None, dict[str, list] | None, str | None]:
    """마지막 WHERE (= baseline gate) 를 떼어낸 raw cypher 와 임계식을 반환.

    반환: (raw_cypher, {변수: [(연산자, 값), ...]}, skip 사유)
    """
    where_matches = list(WHERE_KW_RE.finditer(cypher))
    if not where_matches:
        return (None, None, "no WHERE clause (query carries no baseline gate)")
    w = where_matches[-1]
    r = RETURN_KW_RE.search(cypher, w.end())
    if not r:
        return (None, None, "no RETURN after the final WHERE clause")

    gate_text = cypher[w.end():r.start()]
    predicates: dict[str, list] = {}
    for conjunct in AND_SPLIT_RE.split(gate_text):
        if not conjunct.strip():
            return (None, None, f"empty conjunct in final WHERE clause: {gate_text.strip()!r}")
        m = CONJUNCT_RE.match(conjunct)
        if not m:
            return (
                None,
                None,
                "final WHERE clause is not a pure numeric threshold "
                f"(non-threshold conjunct {conjunct.strip()!r})",
            )
        var, op, literal = m.group(1), m.group(2), m.group(3)
        value = float(literal) if "." in literal else int(literal)
        predicates.setdefault(var, []).append((op, value))

    raw_cypher = (cypher[:w.start()] + cypher[r.start():]).strip()
    return (raw_cypher, predicates, None)


def bounds_of(preds: list) -> tuple[float | None, float | None]:
    """임계식 목록에서 하한/상한 추출 (없으면 None)."""
    lo = hi = None
    for op, value in preds:
        if op in (">=", ">"):
            lo = value if lo is None else max(lo, value)
        elif op in ("<=", "<"):
            hi = value if hi is None else min(hi, value)
        elif op == "=":
            lo = hi = value
    return (lo, hi)


def fmt_num(v) -> str:
    if isinstance(v, float) and not v.is_integer():
        return f"{v:g}"
    return str(int(v))


def render_gate(predicates: dict[str, list]) -> str:
    """평가에 사용한 비교 연산자와 경곗값을 그대로 표시한다."""
    return " AND ".join(
        f"{var}{op}{fmt_num(value)}"
        for var, preds in predicates.items() for op, value in preds
    )


def render_measured(measured: dict[str, float]) -> str:
    if len(measured) == 1:
        return fmt_num(next(iter(measured.values())))
    return " ".join(f"{k}={fmt_num(v)}" for k, v in measured.items())


def suggest(lo, hi, value) -> tuple[float | None, list | None]:
    """측정치 기준 갱신 후보 범위 제안 (참고용 — 자동 적용 X)."""
    if lo is None or hi is None:
        return (None, None)
    if lo == hi:
        # 정확 일치 baseline: 백분율 여유가 없다. 측정치 자체가 갱신 후보.
        return (0.0, [value, value])
    center = (lo + hi) / 2
    if center == 0:
        return (None, None)
    pct = max(round(((hi - center) / center) * 100, 1), 0.5)
    return (pct, [math.floor(value * (1 - pct / 100)), math.floor(value * (1 + pct / 100))])


def main() -> int:
    try:
        candidates = _cq.load_candidates()
    except ValueError as exc:
        print(f'[FAIL] Candidate input scope incomplete: {exc}', file=sys.stderr)
        return 1

    drifts: list[dict] = []
    skipped: list[dict] = []
    typed_evaluations: list[dict] = []
    in_range = 0
    total = 0

    print(f"{'WG':<5} {'P':<3} {'CQ ID':<28} {'baseline gate':<44} {'measured':<12} status")
    print("-" * 125)

    for tier, payload in candidates:
        wg = payload["metadata"]["wg"]
        phase = payload["metadata"]["phase"]
        port = PORTS[wg]
        path = axis.tree_path("logs", wg=wg, phase=phase) / dict(_cq.CANDIDATE_TIERS)[tier]
        rel_path = str(path.relative_to(PROJECT_ROOT))

        for q in payload["questions"]:
            total += 1
            entry = {"wg": wg, "phase": phase, "id": q["id"], "file": rel_path}

            if "evaluation" in q:
                result = _cq.evaluate_typed(wg, q, execute, root=PROJECT_ROOT)
                typed_evaluations.append({**entry, "evaluation": result})
                print(f"{wg:<5} {phase:<3} {q['id']:<28} typed {result['status']} "
                      f"{_cq.typed_summary(result)}")
                if result["status"] == "FAIL":
                    print(f"  {result.get('reason')}")
                continue

            raw_cypher, predicates, reason = parse_gate(q["cypher"])
            if reason:
                skipped.append({**entry, "reason": reason})
                continue

            row, err = execute(port, raw_cypher)
            if row is None:
                skipped.append({**entry, "reason": f"query failed: {err or 'no value'}"})
                continue

            missing = [v for v in predicates if v not in row]
            if missing:
                skipped.append({
                    **entry,
                    "reason": f"gate variable(s) {missing} absent from RETURN columns {list(row)}",
                })
                continue

            measured = {v: row[v] for v in predicates}
            invalid = [name for name, value in measured.items()
                       if isinstance(value, bool) or not isinstance(value, (int, float))
                       or (isinstance(value, float) and not math.isfinite(value))]
            if invalid:
                skipped.append({**entry, "reason":
                    f"gate variable(s) {invalid} did not return finite numeric measurements"})
                continue
            violations = []
            for var, preds in predicates.items():
                for op, value in preds:
                    if not OPS[op](measured[var], value):
                        violations.append(f"{var}={fmt_num(measured[var])} violates {var}{op}{fmt_num(value)}")

            gate_str = render_gate(predicates)
            measured_str = render_measured(measured)

            if not violations:
                in_range += 1
                status = "✅ in range"
            else:
                per_var = {}
                for var, preds in predicates.items():
                    lo, hi = bounds_of(preds)
                    pct, rng = suggest(lo, hi, measured[var])
                    center = (lo + hi) / 2 if (lo is not None and hi is not None) else None
                    per_var[var] = {
                        "baseline_range": [lo, hi],
                        "measured": measured[var],
                        "ratio": round(measured[var] / center, 2) if center else None,
                        "tolerance_pct": pct,
                        "suggested_range": rng,
                    }
                drifts.append({
                    **entry,
                    "category": q.get("category"),
                    "baseline_gate": gate_str,
                    "measured": measured,
                    "violations": violations,
                    "per_variable": per_var,
                })
                first = next(iter(per_var.values()))
                ratio = first.get("ratio")
                status = f"🔴 drift {ratio}×" if ratio else "🔴 drift"

            print(f"{wg:<5} {phase:<3} {q['id']:<28} {gate_str:<44} {measured_str:<12} {status}")

    typed_pass = sum(row["evaluation"]["status"] == "PASS" for row in typed_evaluations)
    typed_fail = len(typed_evaluations) - typed_pass
    evaluated = in_range + len(drifts) + len(typed_evaluations)
    print("-" * 125)
    print("\n=== Summary ===")
    print(f"  Baselines found: {total}")
    print(f"  Evaluated:       {evaluated}/{total}   (in range {in_range}, drift {len(drifts)})")
    print(f"  Typed gates:     PASS={typed_pass}, FAIL={typed_fail}")
    print(f"  Skipped:         {len(skipped)}/{total}  ← NOT evaluated, NOT passing")

    if skipped:
        print("\n=== Skipped (미평가 — 통과가 아니다) ===")
        for s in skipped:
            print(f"  [{s['wg']}/P{s['phase']}/{s['id']}] {s['reason']}")
            print(f"    file: {s['file']}")

    if drifts:
        print("\n=== Drifts (baseline 갱신 권장 — 자동 갱신 X, 사람이 결정) ===")
        for d in drifts:
            print(f"  [{d['wg']}/P{d['phase']}/{d['id']}]  {d.get('category')}")
            print(f"    gate {d['baseline_gate']} → measured {render_measured(d['measured'])}")
            for v in d["violations"]:
                print(f"    violation: {v}")
            for var, info in d["per_variable"].items():
                if info["suggested_range"] is not None:
                    pct = info["tolerance_pct"]
                    print(f"    {var}: suggested ±{pct}% → {info['suggested_range']}")
            print(f"    file: {d['file']}")

    out_dir = PROJECT_ROOT / "logs" / "common" / "data-integrity"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json = out_dir / "baseline_drift_report.json"
    write_json_atomic(out_json, {
        "summary": {
            "total": total,
            "evaluated": evaluated,
            "in_range": in_range,
            "drift": len(drifts),
            "skipped": len(skipped),
            "typed_pass": typed_pass,
            "typed_fail": typed_fail,
        },
        "drifts": drifts,
        "skipped": skipped,
        "typed_evaluations": typed_evaluations,
    })
    print(f"\nResults: {out_json}")

    exit_reasons = []
    if drifts:
        exit_reasons.append(f"{len(drifts)} drifted baseline(s)")
    if skipped:
        exit_reasons.append(f"{len(skipped)} unevaluated baseline(s)")
    if typed_fail:
        exit_reasons.append(f"{typed_fail} failed typed evaluation(s)")
    if total == 0:
        exit_reasons.append("no candidate questions evaluated")
    if exit_reasons:
        print(f"\n🔴 FAIL: {' + '.join(exit_reasons)} — "
              "an unevaluated baseline is not a passing baseline.")
        return 1
    print(f"\n✅ PASS: all {total} baselines evaluated, 0 drift.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
