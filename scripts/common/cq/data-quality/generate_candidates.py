#!/usr/bin/env python3
"""RAN1~RAN5의 네 Phase에서 데이터 품질 CQ 후보를 생성한다.

쓰기 전에 고정 기준값(BASELINES)으로 만든 검사 범위를 실제 DB 관측값과
대조한다. DB 조회 실패나 범위 이탈은 파일 변경 전에 거절한다. RAN1의 관계
없는 노드는 원시 건수와 함께 보고하고, 현재 입력·정규화 규칙으로 참조
무결성을 검사한다.

이어 생성할 Cypher 조건을 기존 후보 파일과 비교한다. 조건 변경과 CQ 누락은
기본적으로 거절하며, 검토한 기준 변경은 `--rebaseline`으로 명시한다.
`--verify-only`는 두 검사를 수행하고 파일을 변경하지 않는다.

재생성 시 기준값에서 파생되는 질문·Cypher를 갱신하고 metadata의 `note`,
`baseline_note`와 질문별 `baseline_note`는 보존한다. 기준값의 변경은 실행
관측값에 자동으로 맞추지 않고, 근거·영향·회귀 검사 결과를 대조해 결정한다.
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common" / "common"))
import axis  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import emitted_gates  # noqa: E402
import reference_integrity  # noqa: E402

#: 이 스크립트가 도는 TSG. **사유**: CQ 데이터셋(logs/tsg/{TSG}/formal/…)이 아직 RAN 에만 있다.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)

# Neo4j HTTP tx endpoint 포트 (WG 별 독립 인스턴스)
PORTS: dict[str, int] = axis.http_ports(COVERED_TSGS)

# 사람이 검토해 pin 한 baseline.
#
# `orphan`/`section` 은 release-aware 재적재(Section/Spec 을 Release 로 re-key)
# 를 반영한 값이다. 그 재적재의 근거·검수 기록 = 각 candidates 파일의
# `baseline_note` 다.
# 나머지 항목은 그 이전 검토 시점 그대로 (±5%/±10% 밴드 안이라 재-pin 사유 없음).
#
# `self_loop` 은 **자기참조 문서 수**다. 엣지로 세면 한 문서가 관계 컬럼을 몇 개나
# 자기 자신으로 채웠는지에 따라 같은 결함이 1 로도 2 로도 세어져, 결함 문서가 하나도
# 늘지 않아도 상한을 넘는다. 실제로 그 일이 벌어져 RAN4 가 엣지로 6→16 이 되었는데
# 그중 새 결함 문서는 2 건뿐이었다. 단위를 문서로 바꾸면 이 수는 곧
# docs/tsg/build/known-limitations/external_data_defects.md §4.2 표의 WG 별 행 수와
# 같아져, 수 하나가 사람이 읽을 수 있는 목록으로 되짚어진다.
#
# `id_missing_tdoc` 는 phase-1 검사인데 모집단이 phase-2 산출까지 삼켰다. RAN3 의
# Summary 는 Spec §4.5 에서 Tdoc 하위 클래스로 선언돼 `:Tdoc` 라벨을 달지만 제출물이
# 아니라 보고서 절이므로 tdocNumber 가 없다 — 얼려 둔 242 는 결함 수가 아니라 그때까지
# 파싱된 요약 수였고, 회의를 더 파싱할 때마다 움직인다. 모집단에서 빼면 5 WG 전부 0 이다.
BASELINES: dict[str, dict[str, int]] = {
    "RAN1": {"orphan": 72, "id_missing_tdoc": 0, "self_loop": 1, "tdoc": 123677, "section": 3942, "cr": 10715, "tr": 26},
    "RAN2": {"orphan": 138, "id_missing_tdoc": 0, "self_loop": 2, "tdoc": 120000, "section": 14397, "cr": 34622, "tr": 8},
    "RAN3": {"orphan": 131, "id_missing_tdoc": 0, "self_loop": 0, "tdoc": 58482, "section": 16268, "cr": 24397, "tr": 12},
    "RAN4": {"orphan": 41, "id_missing_tdoc": 0, "self_loop": 8, "tdoc": 167017, "section": 76704, "cr": 78296, "tr": 100},
    "RAN5": {"orphan": 91, "id_missing_tdoc": 0, "self_loop": 0, "tdoc": 65375, "section": 84103, "cr": 59282, "tr": 3},
}

# 검토 후 기준값을 유지하기로 한 차이. 키는 (WG, 지표), 값은 (관측값, 사유)다.
# 해당 항목은 STALE로 보고하고 CQ 조건도 유지하지만 다른 항목의 재생성을 막지 않는다.
# 관측값이 다시 달라지면 이 예외를 적용하지 않고 전체 쓰기를 차단한다.
ACKNOWLEDGED_STALE: dict[tuple[str, str], tuple[int, str]] = {}

DATE = "2026-09-15"


# --- 임계값 헬퍼 ------------------------------------------------------------
# CQ gate 생성과 실 DB 대조가 **같은 함수**를 쓴다. 두 곳에 임계 산술을 복제하면
# 한쪽만 고쳐져 "검증은 통과하는데 CQ 는 깨지는" 상태가 만들어진다.

def orphan_ceiling(bl: dict[str, int]) -> int:
    return int(bl["orphan"] * 1.10)  # 상한만 (baseline × 1.10)


def id_missing_ceiling(bl: dict[str, int]) -> int:
    return int(max(bl["id_missing_tdoc"], 5) * 1.10)  # 상한만 (max(baseline, 5) × 1.10)


def self_loop_ceiling(bl: dict[str, int]) -> int:
    return max(bl["self_loop"], 0)


def pct5_range(value: int) -> tuple[int, int]:
    return (int(value * 0.95), int(value * 1.05))  # ±5%


def make_phase1_cqs(wg: str) -> list[dict]:
    bl = BASELINES[wg]
    orphan_max = orphan_ceiling(bl)
    id_max = id_missing_ceiling(bl)
    selfloop_max = self_loop_ceiling(bl)
    tdoc_lo, tdoc_hi = pct5_range(bl["tdoc"])

    questions = [
        {
            "id": f"CQ-{wg}-P1-DQ-01",
            "category": "data_quality_orphan",
            "question": f"{wg} KG에서 어떤 관계도 없는 orphan 노드 수가 baseline {bl['orphan']}의 110% 상한 이내인가? (재적재 후 데이터 적재 누락 회귀 감지)",
            "cypher": f"MATCH (n) WHERE NOT (n)--() WITH count(n) AS orphan_count WHERE orphan_count <= {orphan_max} RETURN orphan_count, {orphan_max} AS threshold, 'within_tolerance' AS status",
        },
        {
            "id": f"CQ-{wg}-P1-DQ-02",
            "category": "data_quality_id_missing",
            "question": f"{wg} KG의 제출물 Tdoc 노드 중 tdocNumber 결손 수가 max(baseline {bl['id_missing_tdoc']}, 5)의 110% 상한 이내인가? (핵심 식별자 회귀 감지 — 제출물이 아닌 Summary 하위 클래스는 모집단 밖)",
            "cypher": f"MATCH (t:Tdoc) WHERE NOT t:Summary AND (t.tdocNumber IS NULL OR t.tdocNumber = '') WITH count(t) AS missing_count WHERE missing_count <= {id_max} RETURN missing_count, {id_max} AS threshold, 'within_tolerance' AS status",
        },
        {
            "id": f"CQ-{wg}-P1-DQ-03",
            "category": "data_quality_self_loop",
            "question": f"{wg} KG에서 자기참조 문서 수가 baseline {bl['self_loop']}건 이하인가? (논리 무결성 회귀 감지 — 단위는 엣지가 아니라 문서)",
            "cypher": f"MATCH (n)-[r]->(n) WITH count(DISTINCT n) AS self_loop_count WHERE self_loop_count <= {selfloop_max} RETURN self_loop_count, {selfloop_max} AS threshold, 'within_tolerance' AS status",
        },
        {
            "id": f"CQ-{wg}-P1-DQ-04",
            "category": "data_quality_baseline_tdoc",
            "question": f"{wg} KG의 Tdoc 총 수가 baseline {bl['tdoc']} 대비 ±5% 이내인가? (Phase-6 VDB와의 일관성 베이스라인)",
            "cypher": f"MATCH (t:Tdoc) WITH count(t) AS tdoc_count WHERE tdoc_count >= {tdoc_lo} AND tdoc_count <= {tdoc_hi} RETURN tdoc_count, {tdoc_lo} AS lo, {tdoc_hi} AS hi",
        },
    ]
    if wg == "RAN1":
        questions[0].update({
            "question": "RAN1 KG의 관계 없는 노드 원시 건수를 보고하고, source·현재 canonical 생성 규칙·예상 연결을 검증했을 때 설명되지 않는 참조 무결성 결함이 0건인가?",
            "cypher": "MATCH (n) WHERE NOT (n)--() RETURN count(n) AS raw_orphan_count",
            "evaluation": reference_integrity.evaluation_spec("all_orphans"),
        })
    return questions


def make_phase3_cqs(wg: str) -> list[dict]:
    bl = BASELINES[wg]
    lo, hi = pct5_range(bl["section"])
    return [
        {
            "id": f"CQ-{wg}-P3-DQ-01",
            "category": "data_quality_baseline_section",
            "question": f"{wg} KG의 Section 총 수가 baseline {bl['section']} 대비 ±5% 이내인가? (Phase-7 VDB ts_sections와의 일관성 베이스라인)",
            "cypher": f"MATCH (s:Section) WITH count(s) AS section_count WHERE section_count >= {lo} AND section_count <= {hi} RETURN section_count, {lo} AS lo, {hi} AS hi",
        }
    ]


def make_phase4_cqs(wg: str) -> list[dict]:
    bl = BASELINES[wg]
    lo, hi = pct5_range(bl["cr"])
    return [
        {
            "id": f"CQ-{wg}-P4-DQ-01",
            "category": "data_quality_baseline_cr",
            "question": f"{wg} KG의 CR 총 수가 baseline {bl['cr']} 대비 ±5% 이내인가? (Phase-8 VDB cr_chunks와의 일관성 베이스라인)",
            "cypher": f"MATCH (c:CR) WITH count(c) AS cr_count WHERE cr_count >= {lo} AND cr_count <= {hi} RETURN cr_count, {lo} AS lo, {hi} AS hi",
        }
    ]


def make_phase5_cqs(wg: str) -> list[dict]:
    bl = BASELINES[wg]
    return [
        {
            "id": f"CQ-{wg}-P5-DQ-01",
            "category": "data_quality_baseline_tr",
            "question": f"{wg} KG의 TechnicalReport 총 수가 baseline {bl['tr']}건과 정확히 일치하는가? (TR 적재 회귀 감지, Phase-9 VDB와의 베이스라인)",
            "cypher": f"MATCH (t:TechnicalReport) WITH count(t) AS tr_count WHERE tr_count = {bl['tr']} RETURN tr_count, {bl['tr']} AS expected",
        }
    ]


BUILDERS = {1: make_phase1_cqs, 3: make_phase3_cqs, 4: make_phase4_cqs, 5: make_phase5_cqs}

def out_path_for(wg: str, phase: int) -> Path:
    return axis.tree_path("logs", wg=wg, phase=phase) / "cq_test_dataset.dq_candidates.json"


def make_metadata(wg: str, phase: int) -> dict:
    return {
        "version": "DQ-v1.0",
        "wg": wg,
        "phase": phase,
        "purpose": f"{wg} Phase-{phase} 데이터 품질 회귀 감지 CQ 후보 (Tier 1)",
        "baseline_date": DATE,
        "tolerance": "110% upper bound (orphan), 110% of max(baseline, 5) upper bound (ID), ±5% (count baseline), baseline upper bound (self-loop)",
        "note": "기존 cq_test_dataset.json 미수정. 사용자 머지 검토 후 반영.",
    }


def build_questions() -> dict[tuple[str, int], list[dict]]:
    return {(wg, phase): BUILDERS[phase](wg) for wg in BASELINES for phase in sorted(BUILDERS)}


# --- 실 DB 대조 (쓰기 전 필수 관문) -----------------------------------------
# 각 항목: (baseline 키, 실측 cypher, 이 baseline 이 만들어낼 gate, gate 설명)
# gate = (lo, hi), None = 무제한. lo == hi 면 정확 일치 요구.
LIVE_CHECKS: list[tuple[str, str, object, str]] = [
    (
        "orphan",
        "MATCH (n) WHERE NOT (n)--() RETURN count(n) AS v",
        lambda bl: (None, orphan_ceiling(bl)),
        "P1-DQ-01 gate (+10%)",
    ),
    (
        "id_missing_tdoc",
        "MATCH (t:Tdoc) WHERE NOT t:Summary AND (t.tdocNumber IS NULL OR t.tdocNumber = '') RETURN count(t) AS v",
        lambda bl: (None, id_missing_ceiling(bl)),
        "P1-DQ-02 gate (+10%, 최소 5)",
    ),
    (
        "self_loop",
        "MATCH (n)-[r]->(n) RETURN count(DISTINCT n) AS v",
        lambda bl: (None, self_loop_ceiling(bl)),
        "P1-DQ-03 gate (상한)",
    ),
    (
        "tdoc",
        "MATCH (t:Tdoc) RETURN count(t) AS v",
        lambda bl: pct5_range(bl["tdoc"]),
        "P1-DQ-04 gate (±5%)",
    ),
    (
        "section",
        "MATCH (s:Section) RETURN count(s) AS v",
        lambda bl: pct5_range(bl["section"]),
        "P3-DQ-01 gate (±5%)",
    ),
    (
        "cr",
        "MATCH (c:CR) RETURN count(c) AS v",
        lambda bl: pct5_range(bl["cr"]),
        "P4-DQ-01 gate (±5%)",
    ),
    (
        "tr",
        "MATCH (t:TechnicalReport) RETURN count(t) AS v",
        lambda bl: (bl["tr"], bl["tr"]),
        "P5-DQ-01 gate (정확 일치)",
    ),
]


def query_dict(port: int, cypher: str) -> tuple[dict | None, str | None]:
    """생성 전 대조도 실행기와 같은 단일 집계 행 계약으로 읽는다."""
    from run_all import execute_dict
    return execute_dict(port, cypher, timeout=60)


def query_scalar(port: int, cypher: str) -> tuple[int | None, str | None]:
    row, error = query_dict(port, cypher)
    if row is None:
        return None, error
    try:
        value = next(iter(row.values()))
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError('count observation must be a nonnegative integer')
        return value, None
    except (StopIteration, TypeError, ValueError) as exc:
        return None, str(exc)


def fmt_gate(lo: int | None, hi: int | None) -> str:
    if lo is not None and hi is not None:
        return f"={lo}" if lo == hi else f"[{lo}, {hi}]"
    if hi is not None:
        return f"<= {hi}"
    if lo is not None:
        return f">= {lo}"
    return "(no gate)"


def verify_baselines() -> list[dict]:
    """하드코딩 baseline vs 실 DB 대조. 문제 항목 목록 반환 (빈 목록 = 정합)."""
    problems: list[dict] = []

    print("=== BASELINE 대조 (실 DB) ===")
    header = f"{'WG':<6} {'metric':<16} {'baseline':>10} {'gate':>18} {'live':>10} {'delta':>12}  verdict"
    print(header)
    print("-" * len(header))

    for wg, bl in BASELINES.items():
        port = PORTS[wg]
        for key, cypher, gate_fn, gate_desc in LIVE_CHECKS:
            if wg == "RAN1" and key == "orphan":
                evaluation = reference_integrity.evaluate(
                    axis.PROJECT_ROOT, wg, make_phase1_cqs(wg)[0], query_dict)
                live = evaluation["raw_orphan_count"]
                live_text = str(live) if type(live) is int else "?"
                delta_text = f"{live - bl[key]:+d}" if type(live) is int else "?"
                verdict = evaluation["status"]
                print(f"{wg:<6} {key:<16} {bl[key]:>10} {'defects = 0':>18} {live_text:>10} {delta_text:>12}  {verdict}")
                print(f"  raw_backfill={evaluation['raw_backfill_orphan_count']}; "
                      f"explained={evaluation['explained_count']}; defects={evaluation['defect_count']}; "
                      f"source_generation_errors={len(evaluation['source_generation_errors'])}; "
                      f"historical_raw_gate={fmt_gate(*gate_fn(bl))}; {evaluation['reason']}")
                if verdict != "PASS":
                    problems.append({
                        "wg": wg, "metric": key, "baseline": bl[key], "live": live,
                        "kind": "reference_integrity", "evaluation": evaluation,
                        "detail": evaluation["reason"],
                    })
                continue
            live, err = query_scalar(port, cypher)
            lo, hi = gate_fn(bl)
            gate_str = fmt_gate(lo, hi)
            if live is None:
                print(f"{wg:<6} {key:<16} {bl[key]:>10} {gate_str:>18} {'?':>10} {'?':>12}  🔴 UNVERIFIABLE ({err})")
                problems.append({
                    "wg": wg, "metric": key, "baseline": bl[key], "gate": gate_str,
                    "live": None, "kind": "unverifiable", "detail": err or "no value",
                    "gate_desc": gate_desc,
                })
                continue

            delta = live - bl[key]
            ratio = f"{live / bl[key]:.2f}x" if bl[key] else "n/a"
            stale = (lo is not None and live < lo) or (hi is not None and live > hi)
            ack = ACKNOWLEDGED_STALE.get((wg, key))
            acknowledged = stale and ack is not None and ack[0] == live
            verdict = ("🟡 STALE(승인)" if acknowledged else "🔴 STALE") if stale else "✅ ok"
            print(f"{wg:<6} {key:<16} {bl[key]:>10} {gate_str:>18} {live:>10} {delta:>+12}  {verdict} ({ratio})")
            if stale:
                problems.append({
                    "wg": wg, "metric": key, "baseline": bl[key], "gate": gate_str,
                    "live": live, "delta": delta, "ratio": ratio,
                    "kind": "stale_ack" if acknowledged else "stale",
                    "reason": ack[1] if acknowledged else None,
                    "gate_desc": gate_desc,
                })

    return problems


def print_acknowledged(problems: list[dict]) -> None:
    rows = [p for p in problems if p["kind"] == "stale_ack"]
    if not rows:
        return
    print(f"\n=== 🟡 승인된 STALE {len(rows)}건 (재고정하지 않기로 닫은 drift) ===")
    for p in rows:
        print(f"  [{p['wg']}] {p['metric']}: baseline {p['baseline']} → live {p['live']} "
              f"({p['delta']:+d}) — 게이트는 계속 STALE 로 찍는다")
        print(f"    사유: {p['reason']}")


def report_and_abort(problems: list[dict]) -> int:
    stale = [p for p in problems if p["kind"] == "stale"]
    unverifiable = [p for p in problems if p["kind"] == "unverifiable"]
    reference_failures = [p for p in problems if p["kind"] == "reference_integrity"]

    print("\n🔴 ABORT — 파일을 하나도 쓰지 않았습니다.")
    print("   현재 참조 무결성 또는 수치 기준값 검증에 차단 사유가 있습니다.\n")

    if reference_failures:
        print(f"=== 참조 무결성 검증 실패 {len(reference_failures)}건 ===")
        for p in reference_failures:
            result = p["evaluation"]
            print(f"  [{p['wg']}] raw_orphan={p['live']}; defects={result['defect_count']}; "
                  f"source_generation_errors={len(result['source_generation_errors'])}; {p['detail']}")
        print("  source·canonical 생성 규칙·예상 연결을 대조해 결함을 수리한 뒤 재검증하세요.")

    if stale:
        print(f"=== STALE baseline {len(stale)}건 (WG 별) ===")
        for wg in BASELINES:
            rows = [p for p in stale if p["wg"] == wg]
            if not rows:
                continue
            print(f"  [{wg}]")
            for p in rows:
                print(f"    {p['metric']:<16} baseline {p['baseline']} → live {p['live']} "
                      f"({p['delta']:+d}, {p['ratio']}) — {p['gate_desc']} {p['gate']} 를 벗어남")

    if unverifiable:
        print(f"\n=== 검증 불가 {len(unverifiable)}건 (DB 조회 실패) ===")
        for p in unverifiable:
            print(f"  [{p['wg']}] {p['metric']}: {p['detail']}")
        print("  검증하지 못한 baseline 은 검증된 baseline 이 아닙니다. Neo4j 기동 후 재실행하세요.")

    print("\n수치 기준값 차이의 다음 단계 (저장소의 작업 규칙에 따라 근거·영향과 실행·반례·회귀 결과를 대조):")
    print("  1. 위 delta 가 의도된 적재 변화인지, 감지해야 할 회귀인지 판단")
    print("  2. 수치 기준값의 의도된 변화라면 해당 (WG, 지표) 칸의 BASELINES 리터럴만 갱신")
    print("     (metadata.baseline_date 는 파일 생성일이라 재고정 대상이 아니다 — 손대지 말 것)")
    print("  3. 갱신 근거를 docs/common/baselines/README.md 「CQ baseline 재고정 이력」에 남긴 뒤 재실행")
    print("  4. 들여다봤는데 원인을 모르겠다면 재고정하지 말고 ACKNOWLEDGED_STALE 에 실측치와")
    print("     사유를 적는다 — 대역은 그대로 두고 이 칸만 다른 칸의 재고정을 막지 않게 된다")
    print("  🔴 실측치로 자동 동기화 금지 — baseline 의 회귀 감지 능력이 사라집니다.")
    if reference_failures:
        print("  RAN1 참조 무결성 실패에는 기준값 재고정이나 STALE 승인을 적용하지 않습니다.")
    return 1


USAGE = """usage: generate_candidates.py [--verify-only] [--rebaseline]

  (인자 없음)     검증 통과 시 20개 candidates 파일 재생성
  --verify-only   쓰기 없이 검증만 (게이트 진입점)
  --rebaseline    cypher gate 가 바뀌거나 디스크의 CQ 가 빠지는 재생성을 명시적으로 승인
"""


def main(argv: list[str] | None = None) -> int:
    flags = emitted_gates.parse_flags(sys.argv[1:] if argv is None else argv, USAGE)
    if flags is None:
        return 2
    verify_only, rebaseline = flags

    live_problems = verify_baselines()
    blocking = [p for p in live_problems if p["kind"] != "stale_ack"]
    print_acknowledged(live_problems)
    if blocking:
        return report_and_abort(blocking)
    print("\n✅ 차단 사유 없음 — 참조 무결성과 수치 기준값 검증 완료")

    return emitted_gates.run(build_questions(), out_path_for, make_metadata,
                             verify_only=verify_only, rebaseline=rebaseline,
                             label="candidates", literal_name="BASELINES",
                             note_place="candidates 의 baseline_note")


if __name__ == "__main__":
    sys.exit(main())
