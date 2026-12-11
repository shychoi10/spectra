#!/usr/bin/env python3
"""선언된 모든 tier의 후보 CQ를 실행하는 회귀 감지 도구. 기존 cq_test_dataset.json은 변경하지 않는다.

검사 대상은 아래 ``CANDIDATE_TIERS``에 선언한다. tier 추가 시 별도 문항 수 설명이
실제 선언과 불일치하지 않도록 여기에는 문항 수를 중복해서 기록하지 않는다.
"""
from __future__ import annotations
import importlib
import json
import math
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common" / "common"))
import axis  # noqa: E402
from atomic_io import write_text_atomic  # noqa: E402

# Neo4j 자격증명은 공통 credentials 모듈이 작업 소스의 .env에서 읽는다.
_SCRIPTS_COMMON = Path(__file__).resolve().parents[4] / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import emitted_gates  # noqa: E402
import reference_integrity  # noqa: E402

#: 이 스크립트가 도는 TSG. **사유**: CQ 데이터셋(logs/tsg/{TSG}/formal/…)이 아직 RAN 에만 있다.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)
PORTS = axis.http_ports(COVERED_TSGS)

#: 회귀 감지 대상 tier. 같은 디렉터리에서 파일명 접미로 구분한다.
#: tier 이름과 파일명 접미를 함께 선언하여, 새 tier 추가 시 출력 이름과
#: 실제 파일 사이의 불일치를 방지한다.
CANDIDATE_TIERS = (
    ("T1", "cq_test_dataset.dq_candidates.json"),
    ("T2", "cq_test_dataset.dq_tier2_candidates.json"),
    ("T3", "cq_test_dataset.dq_tier3_candidates.json"),
    ("T4", "cq_test_dataset.dq_tier4_candidates.json"),
)
TIER_GENERATORS = dict(zip((tier for tier, _ in CANDIDATE_TIERS),
                          ('generate_candidates', 'generate_tier2', 'generate_tier3', 'generate_tier4')))


def candidate_files() -> list[tuple[str, Path]]:
    """생성기 선언 전체를 따르므로 디스크에서 사라진 파일도 검사 대상이다."""
    return [(tier, path) for tier, path, _, _, _ in declared_candidates()]


def declared_candidates() -> list[tuple[str, Path, str, int, list[dict]]]:
    out = []
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    for tier, suffix in CANDIDATE_TIERS:
        questions = importlib.import_module(TIER_GENERATORS[tier]).build_questions()
        for (wg, phase), rows in sorted(questions.items()):
            if wg in WGS:
                out.append((tier, axis.tree_path('logs', wg=wg, phase=phase)/suffix, wg, phase, rows))
    return out


def load_candidates() -> list[tuple[str, dict]]:
    """모든 파일·문항·쿼리·평가 선언을 확인한 뒤에만 서비스에 접속한다."""
    candidates, errors = [], []
    for tier, path, wg, phase, expected in declared_candidates():
        try:
            payload = emitted_gates.load_existing(path)
            if payload is None:
                raise ValueError('declared candidate file is missing')
            meta = payload['metadata']
            actual = payload['questions']
            if meta.get('wg') != wg or type(meta.get('phase')) is not int or meta['phase'] != phase:
                raise ValueError('metadata scope differs from generator')
            actual_index = emitted_gates.question_index(actual, str(path))
            expected_index = emitted_gates.question_index(expected, 'generator declaration')
            if (actual_index.keys() != expected_index.keys()
                    or any(not emitted_gates.same_generated_field(actual_index[key], fresh, field)
                           for key, fresh in expected_index.items()
                           for field in emitted_gates.GATE_QUESTION_KEYS)):
                raise ValueError('question IDs or queries differ from generator')
            candidates.append((tier, payload))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f'{path}: {exc}')
    if errors or not candidates:
        raise ValueError('\n'.join(errors) or 'no declared candidate datasets')
    return candidates


def _query_row(port: int, cypher: str, *, timeout: float) -> tuple[list, list | None, str | None]:
    """집계 CQ 한 문장을 실행하고 열 이름과 최대 한 행의 응답을 검사한다."""
    try:
        body = json.dumps({"statements": [{"statement": cypher}]}, allow_nan=False).encode()
        req = urllib.request.Request(
            f"http://localhost:{port}/db/neo4j/tx/commit", data=body,
            headers={"Content-Type": "application/json",
                     "Authorization": credentials.neo4j_http_authorization()})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.load(response)
        if not isinstance(payload, dict):
            raise ValueError("query response must be an object")
        if payload.get("errors"):
            return [], None, str(payload["errors"])
        results = payload.get("results")
        if not isinstance(results, list) or len(results) != 1 or not isinstance(results[0], dict):
            raise ValueError("query requires exactly one statement result")
        columns, rows = results[0].get("columns"), results[0].get("data")
        if (not isinstance(columns, list) or not columns
                or any(not isinstance(column, str) or not column for column in columns)
                or len(set(columns)) != len(columns)):
            raise ValueError("query columns must be unique nonempty strings")
        if not isinstance(rows, list) or len(rows) > 1:
            raise ValueError("aggregate query requires at most one row")
        if not rows:
            return columns, None, None
        row = rows[0].get("row") if isinstance(rows[0], dict) else None
        if not isinstance(row, list) or len(row) != len(columns):
            raise ValueError("query row does not match its columns")
        return columns, row, None
    except Exception as exc:  # noqa: BLE001
        return [], None, str(exc)


def execute(port: int, cypher: str) -> tuple[str, list, str | None]:
    _, row, error = _query_row(port, cypher, timeout=15)
    if error is not None:
        return "FAIL", [], error
    if row is None:
        return "NO_DATA", [], None
    # 숫자형 CQ는 첫 열에 건수나 평균을 반환한다.
    # 나머지 열은 추가 측정값·임계값·선택적인 상태 문자열이다.
    if (isinstance(row[0], bool) or not isinstance(row[0], (int, float)) or row[0] < 0
            or any(value is None or isinstance(value, bool)
                   or (isinstance(value, float) and not math.isfinite(value)) for value in row)):
        return "FAIL", [], "numeric CQ returned a missing or invalid measurement"
    return "PASS", row, None


def execute_dict(port: int, cypher: str, *, timeout: float = 15) -> tuple[dict | None, str | None]:
    """검사한 집계 응답을 열 이름과 값의 딕셔너리로 반환한다."""
    columns, row, error = _query_row(port, cypher, timeout=timeout)
    if error is not None or row is None:
        return None, error if error is not None else "no row"
    return dict(zip(columns, row)), None


def evaluate_typed(wg: str, question: dict, execute_dict_fn, *, root: Path | None = None) -> dict:
    """참조 무결성 CQ를 평가하고 예외나 잘못된 판정 형식을 FAIL로 반환한다."""
    try:
        result = reference_integrity.evaluate(
            root if root is not None else axis.PROJECT_ROOT, wg, question, execute_dict_fn)
        if not isinstance(result, dict) or result.get("status") not in ("PASS", "FAIL"):
            raise ValueError("typed evaluator returned an invalid verdict")
        json.dumps(result, allow_nan=False)
        return result
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        return {"status": "FAIL", "reason": f"typed evaluation failed: {exc}",
                "raw_orphan_count": None, "raw_backfill_orphan_count": None,
                "explained_count": 0, "defect_count": 1, "defects": [],
                "source_generation_errors": [str(exc)], "evidence": {}}


def typed_summary(result: dict) -> str:
    return (f"raw_orphan_count={result.get('raw_orphan_count')} "
            f"raw_backfill_orphan_count={result.get('raw_backfill_orphan_count')} "
            f"defect_count={result.get('defect_count')}")


def evaluate_candidate(wg: str, question: dict) -> tuple[str, object, str | None]:
    if "evaluation" in question:
        result = evaluate_typed(wg, question, execute_dict)
        return result["status"], result, result.get("reason") if result["status"] == "FAIL" else None
    return execute(PORTS[wg], question["cypher"])


def main() -> int:
    try:
        candidates = load_candidates()
    except ValueError as exc:
        print(f'[FAIL] Candidate input scope incomplete: {exc}', file=sys.stderr)
        return 1

    summary = {"PASS": 0, "NO_DATA": 0, "FAIL": 0}
    rows_out = []

    print(f"{'WG':<5} {'P':<3} {'Tier':<5} {'CQ ID':<28} {'Status':<8} Value / Error")
    print("-" * 110)
    for tier, payload in candidates:
        wg = payload["metadata"]["wg"]
        phase = payload["metadata"]["phase"]
        for q in payload["questions"]:
            status, val, err = evaluate_candidate(wg, q)
            summary[status] += 1
            v = typed_summary(val) if "evaluation" in q else (err if err else str(val))[:60]
            print(f"{wg:<5} {phase:<3} {tier:<5} {q['id']:<28} {status:<8} {v}")
            if "evaluation" in q and err:
                print(f"  {err}")
            rows_out.append({"wg": wg, "phase": phase, "tier": tier, "id": q["id"],
                             "status": status, "value": val, "error": err})
    print("-" * 110)
    total = sum(summary.values())
    print(f"\nSummary: PASS={summary['PASS']}, NO_DATA={summary['NO_DATA']}, FAIL={summary['FAIL']} (total {total})")

    out_path = axis.PROJECT_ROOT / "logs" / "common" / "cq-data-quality" / "last_run_results.json"
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(out_path, json.dumps({"summary": summary, "rows": rows_out},
                                              ensure_ascii=False, indent=2, allow_nan=False))
    except (OSError, TypeError, ValueError) as exc:
        print(f"[FAIL] Results could not be published: {exc}", file=sys.stderr)
        return 1
    print(f"Results: {out_path}")

    if summary["FAIL"] or summary["NO_DATA"]:
        print("\n🔴 회귀 감지: NO_DATA 또는 FAIL 발생. 재적재·재임베딩 변동 의심.")
        return 1
    # 후보 파일이 없으면 CQ 실행 루프와 위의 실패 판정을 모두 건너뛴다.
    # 이 경우 실제 CQ를 검사한 것으로 보고하지 않도록 실패 처리한다.
    if total == 0:
        print("\n🔴 실행한 CQ 가 0건이다. 후보 파일 경로(CANDIDATE_TIERS · axis.tree_path)를 확인할 것.")
        return 1
    print(f"\n✅ All {total} CQ PASS — 데이터 무결성 baseline 유지")
    return 0


if __name__ == "__main__":
    sys.exit(main())
