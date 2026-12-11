#!/usr/bin/env python3
"""initialize_fresh_contract.py — 새 설치의 E-4 최초 측정값과 검사 기준을 저장한다.

Spec: docs/common/process/internal_deployment_readiness.md; 각 WG E-4 anchor_health_spec §2·§11.
Ontology: email-ontology.ttl ANCHORS 상태·스코프·보존 불변식.
Cycle: E-3 완료 → 최초 계획 → 기존 전이 → 기존 멱등 전이 → 실측값 저장 → 기존 CQ.
배경: 과거 DB의 계약 수치를 새 DB에 가져오지 않고 현재 원문·산출·DB 식별정보와 함께 기록한다.
사용: bootstrap stages의 --wg RAN1 --phase prepare|transition|verify|seal.
LLM 호출: 없음. 측정은 READ 세션과 payload scroll/count. 전이는 기존 01.main만 호출한다.

계획·시도·첫 상태 전이 검증 기록은 덮어쓰지 않는다. 계약은 scope·transition의 최초 기록과
audit·qdrant·tds·sci·ccr의 실측 기록을 저장한다. 재실행은 식별정보와 값이 같은지 확인하며,
SCI 절에는 현재 범위의 채널별 계산 가능 개체 수와 재현 표본을 함께 기록한다. audit 절의
manifest에는 같은 그래프의 상태·채널·corroboration 계수를 저장한다. θ와 건강도 CQ는 이
계약을 대조하며, 과거 개발 환경의 계수나 표본 식별자로 대신하지 않는다.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from datetime import datetime, timezone
import urllib.request

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common/bootstrap"))
from bootstrap_runtime import Refused, bootstrap_lock, file_hash, relative_file  # noqa: E402

_spec = importlib.util.spec_from_file_location("email_e4_initial_contract", HERE / "scope_contract.py")
contract = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(contract)
FRESH_ROOT = contract.FRESH_ROOT
CONFIG = Path("ontology/config/tsg/RAN/email/common/e4_cq_questions.json")
E3 = ("reset", "embed", "hard_anchors", "theta_prune", "deterministic", "cr_anchors", "cq")
KEYS = ("nodes", "rels", "anchors_total", "active", "stale", "candidate")
SECTIONS = {"scope", "transition", "audit", "qdrant", "tds", "sci", "ccr"}


def canonical(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def digest(value) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def read(path: Path):
    relative_file(ROOT, path)
    return json.loads(path.read_text(encoding="utf-8"))


def immutable(path: Path, value) -> None:
    """새 파일은 임시 파일을 하드링크해 저장하고, 기존 파일은 값이 같은지 확인한다."""
    relative_file(ROOT, path)
    if path.exists():
        if read(path) != value:
            raise Refused("E-4 불변 검증 기록의 기존 값이 다르다: " + relative_file(ROOT, path))
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".e4-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(canonical(value))
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError:
            if read(path) != value:
                raise Refused("E-4 검증 기록 생성 중 기존 값이 달라졌다")
    finally:
        os.unlink(tmp)


def wg_dir(wg: str) -> Path:
    configured = os.environ.get(contract.FRESH_ROOT_ENV)
    base = Path(configured) if configured else None
    if base is not None and not base.is_absolute():
        base = ROOT / base
    if base is None or base.resolve() != (ROOT / FRESH_ROOT).resolve():
        raise Refused("E-4 최초 계약에는 설치기의 명시적 고정 계약 루트가 필요하다")
    return ROOT / FRESH_ROOT / wg


def phase4(wg: str) -> Path:
    return ROOT / "logs/tsg/RAN/email" / wg / "phase-4"


def source_files(state: dict, wg: str) -> dict:
    """선택 WG 메일 원문·정규 레코드·E-3 산출만 묶는다. 다른 WG/논문/전체 logs는 순회하지 않는다."""
    prefixes = (f"data/corpus/tsg/RAN/email/{wg}/", f"logs/tsg/RAN/email/{wg}/phase-3/")
    selected = {name: sha for name, sha in state.get("artifacts", {}).items()
                if name.startswith(prefixes)}
    required = [f"data/corpus/tsg/RAN/email/{wg}/threads.jsonl",
                f"logs/tsg/RAN/email/{wg}/phase-3/s4_theta_derivation.json"]
    if any(name not in selected for name in required) or not any(
            name.startswith(prefixes[0] + "source/") for name in selected):
        raise Refused("E-4 신원에 원문·정규 메일·E-3 θ 산출의 SHA 검증 기록이 없다")
    for name, sha in selected.items():
        path = ROOT / name
        relative_file(ROOT, path)
        if not path.is_file() or file_hash(path) != sha:
            raise Refused("E-4 선행 원문·산출 SHA가 다르다: " + name)
    return dict(sorted(selected.items()))


def identity(wg: str) -> tuple[dict, dict]:
    state = read(ROOT / "logs/common/bootstrap/state.json")
    scope_path = ROOT / "logs/common/bootstrap/scope.json"
    scope = read(scope_path)
    if state.get("schema") != 2 or not state.get("started") or state.get("context", {}).get("scope") != scope:
        raise Refused("E-4 최초 계약에는 신원 계약이 있는 진행 중 설치가 필요하다")
    if wg not in scope.get("wgs", []):
        raise Refused("E-4 WG가 설치 scope 밖이다")
    previous = {}
    for stage in E3:
        key = f"email.p3.{stage}@{wg}"
        rec = state.get("steps", {}).get(key, {})
        if rec.get("status") != "done" or rec.get("exit") != 0:
            raise Refused("E-4보다 먼저 E-3 단계가 완료되어야 한다: " + key)
        previous[key] = rec
    import run_bootstrap
    resources = run_bootstrap.resource_checkpoint()
    if resources != state.get("resources"):
        raise Refused("E-4 측정 직전 DB·컬렉션 신원이 설치 checkpoint와 다르다")
    if not resources.get("neo4j", {}).get(wg) or not resources.get("qdrant"):
        raise Refused("E-4 DB·컬렉션의 읽기 전용 신원을 얻지 못했다")
    value = {"build_id": state["started"], "context_sha256": digest(state["context"]),
             "scope_sha256": file_hash(scope_path), "resources": resources,
             "e3_steps": previous, "sources": source_files(state, wg),
             "cq_config_sha256": file_hash(ROOT / CONFIG)}
    return value, state


def predicate_digest(wg: str) -> str:
    """현재 CQ 코드를 실행하지 않고 질문 술어·순서·finalize AST의 신원을 잰다."""
    path = ROOT / "scripts/tsg/RAN/email" / wg / "phase-4/verification/cq_probe_anchor_health.py"
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as exc:
        raise Refused("E-4 CQ 생산자 소스가 없거나 Python 문법이 다르다: " + wg) from exc
    names = [f"cq{i}" for i in range(1, 11)] + ["finalize"]
    chosen = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names
              or isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ORDER" for t in node.targets)]
    functions = [node.name for node in chosen if isinstance(node, ast.FunctionDef)]
    if sorted(functions) != sorted(names) or sum(isinstance(node, ast.Assign) for node in chosen) != 1:
        raise Refused("E-4 CQ 생산자는 cq1~cq10·finalize와 단일 ORDER가 필요하다: " + wg)
    return hashlib.sha256(ast.dump(ast.Module(body=chosen, type_ignores=[]), include_attributes=False).encode()).hexdigest()


def dataset() -> dict:
    value = read(ROOT / CONFIG)
    questions = value.get("questions", [])
    if value.get("kind") != "authored_email_e4_cq_metadata" or [q.get("id") for q in questions] != [
            f"CQ-4-{n}" for n in range(1, 11)] or any(q.get("blocking") is not True or not q.get(
                "question") or not q.get("category") for q in questions):
        raise Refused("E-4 CQ 메타데이터는 순서가 고정된 10개 blocking 질문이어야 한다")
    expected = value.get("predicate_ast_sha256")
    wgs = [f"RAN{i}" for i in range(1, 6)]
    if not isinstance(expected, dict) or set(expected) != set(wgs):
        raise Refused("E-4 CQ 술어 SHA는 5개 WG의 현행 선언이어야 한다")
    if any(predicate_digest(wg) != expected[wg] for wg in wgs):
        raise Refused("E-4 CQ 생산자 술어와 검토된 설정 SHA가 다르다")
    return {"schema": 1, "basis": value["basis"], "source": CONFIG.as_posix(),
            "source_sha256": file_hash(ROOT / CONFIG), "sources": value["sources"],
            "predicate_ast_sha256": value["predicate_ast_sha256"], "questions": questions}


def module(wg: str, prefix: str, *, measure: bool = True):
    path = ROOT / "scripts/tsg/RAN/email" / wg / "phase-4/neo4j" / {
        "01": "01_release_supersession_demo.py", "02": "02_tds_release_drift.py",
        "03": "03_sci_semantic_cohesion.py", "04": "04_ccr_coverage.py",
        "05": "05_theta_manifest.py"}[prefix]
    result = contract.load_measurement(path)
    if not measure:
        # 01은 계약을 main 안에서 읽는다. 다른 측정 모듈을 실행 가능하게 바꾸는 경로는 없다.
        if prefix != "01":
            raise Refused("E-4 계약 없는 측정 모듈을 실행 모듈로 사용할 수 없다")
        result._EMAIL_E4_MEASUREMENT_ONLY = False
    return result


def measure_scope(m01) -> dict:
    driver = m01.GraphDatabase.driver(m01.NEO4J_URI, auth=m01.NEO4J_AUTH)
    try:
        with driver.session(default_access_mode=m01.READ_ACCESS) as sess:
            audit = m01.q(sess, m01.CY_AUDIT)[0]
            rows = m01.q(sess, m01.CY_SCOPE)
            scope, _, _ = m01._scope_of(rows)
            transition, evidence = m01.measure_transition(sess, rows, audit)
    finally:
        driver.close()
    if set(audit) != set(KEYS) or any(type(audit[k]) is not int or audit[k] < 0 for k in KEYS):
        raise Refused("E-4 감사 계수 형식이 다르다")
    return {"scope": scope, "transition": transition, "audit": audit, "measure": evidence}


def qdrant_counts(wg: str) -> tuple[dict, dict]:
    # CQ coll_count와 같은 exact=True 읽기 전용 count다. 컬렉션이 없으면 예외로 중단한다.
    value = {}
    for suffix, key in (("ts_sections", "ts_sections_points"), ("email_chunks", "email_chunks_points")):
        name = wg.lower() + "_" + suffix
        request = urllib.request.Request(f"http://localhost:6333/collections/{name}/points/count",
                                         data=b'{"exact":true}',
                                         headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=120) as response:
            count = json.load(response)["result"]["count"]
        if type(count) is not int or count < 0:
            raise Refused("E-4 Qdrant exact count 형식이 다르다")
        value[key] = count
    return value, {"method": "POST /collections/{collection}/points/count exact=True"}


def expected_after(before: dict, transition: dict) -> dict:
    stale = transition["stale_total"]
    delta = stale - before["stale"]
    if type(stale) is not int or delta < 0 or delta > before["active"]:
        raise Refused("E-4 전이 술어 예측이 기존 상태 보존과 양립하지 않는다")
    after = dict(before)
    after.update(active=before["active"] - delta, stale=stale)
    return after


def within_plan(plan: dict, live: dict, *, completed: bool = False) -> None:
    if live["scope"] != plan["scope"] or live["transition"] != plan["transition"]:
        raise Refused("E-4 최초 스코프·시간 술어가 달라졌다")
    before, after, audit = plan["audit_before"], plan["expected_after"], live["audit"]
    preserved = all(audit[k] == before[k] for k in ("nodes", "rels", "anchors_total", "candidate"))
    preserved = preserved and audit["active"] + audit["stale"] == before["active"] + before["stale"]
    monotonic = after["active"] <= audit["active"] <= before["active"] and before["stale"] <= audit["stale"] <= after["stale"]
    if not preserved or not monotonic or (completed and audit != after):
        raise Refused("E-4 실제 전이가 최초 보존·전이 예측과 다르다")
    if live["measure"].get("era_starts") != plan["measure"].get("era_starts"):
        raise Refused("E-4 전이의 release 별 시작 시점 근거가 바뀌었다")


def load_plan(wg: str, current_identity: dict) -> tuple[Path, dict]:
    directory = wg_dir(wg)
    plan = read(directory / "plan.json")
    if plan.get("identity") != current_identity:
        raise Refused("E-4 최초 계획의 원문·scope·build·DB 신원이 다르다")
    doc = contract.load(wg, directory / contract.CONTRACT_NAME)
    records = doc["ratifications"]
    if len(records) not in (1, 2) or records[0].get("sections") != {
            "scope": plan["scope"], "transition": plan["transition"]} or records[0].get(
                "provenance", {}).get("plan_sha256") != digest(plan):
        raise Refused("E-4 최초 계약의 계획·추가 이력 형식이 다르다")
    return directory, plan


def require_done(state: dict, wg: str, stage: str) -> None:
    rec = state.get("steps", {}).get(f"email.p4.{stage}@{wg}", {})
    if rec.get("status") != "done" or rec.get("exit") != 0:
        raise Refused("E-4 선행 단계가 완료되지 않았다: " + stage)


def prepare(wg: str, ident: dict, state: dict) -> None:
    directory = wg_dir(wg)
    cq_dataset = dataset()
    m01 = module(wg, "01")
    live = measure_scope(m01)
    confirmed, confirmed_state = identity(wg)
    if (confirmed, confirmed_state) != (ident, state):
        raise Refused("E-4 최초 스코프 측정 도중 원문·DB 신원 또는 설치 상태가 바뀌었다")
    planned = directory / "plan.json"
    if planned.exists():
        plan = read(planned)
        if plan.get("identity") != ident:
            raise Refused("E-4 기존 최초 계획의 신원이 다르다")
        within_plan(plan, live)
    else:
        known = ("s3_release_supersession_si_stats.json", "s3_tds_stats.json", "s3_sci_stats.json",
                 "s3_ccr_stats.json", "s3_theta_manifest.json", "cq_test_dataset.json")
        if directory.exists() and any(directory.iterdir()) or any((phase4(wg) / name).exists() for name in known):
            raise Refused("E-4 최초 계획 없는 과거 실행 기록을 새 DB 계약으로 수용하지 않는다")
        plan = {"schema": 1, "wg": wg, "identity": ident, "scope": live["scope"],
                "transition": live["transition"], "measure": live["measure"],
                "audit_before": live["audit"], "expected_after": expected_after(live["audit"], live["transition"])}
        immutable(planned, plan)
    document = {"wg": wg, "description": "새 설치의 원문·E-3·DB 신원에 결속된 E-4 최초 실측 계약",
                "ratifications": [{"seq": 1, "ratified_run": ident["build_id"],
                    "basis": "E-3 완료 후 실제 스코프 및 기존 시간 술어의 읽기 전용 전이 예측",
                    "provenance": {"kind": "fresh_initial_plan", "plan_sha256": digest(plan),
                                   "identity_sha256": digest(ident)},
                    "sections": {"scope": plan["scope"], "transition": plan["transition"]}}]}
    target = directory / contract.CONTRACT_NAME
    if target.exists():
        load_plan(wg, ident)
    else:
        immutable(target, document)
    immutable(phase4(wg) / "cq_test_dataset.json", cq_dataset)
    print(f"E4_PREPARED {wg} scope={digest(plan['scope'])} input_files={len(ident['sources'])}")


def valid_record(record: dict, plan: dict, *, idempotent: bool) -> None:
    if not isinstance(record, dict):
        raise Refused("E-4 전이 기록은 JSON 객체여야 한다")
    before, after = record.get("audit_before"), record.get("audit_after")
    if not isinstance(before, dict) or not isinstance(after, dict) or any(
            type(audit.get(key)) is not int or audit[key] < 0
            for audit in (before, after) for key in KEYS):
        raise Refused("E-4 전이 기록의 감사 계수는 음수가 아닌 정수여야 한다")
    partial = {"scope": plan["scope"], "transition": plan["transition"], "audit": before,
               "measure": plan["measure"]}
    within_plan(plan, partial)
    if {k: after[k] for k in KEYS} != plan["expected_after"] or idempotent and any(before[k] != after[k] for k in KEYS):
        raise Refused("E-4 전이 기록이 예측·멱등 감사와 다르다")
    si = record.get("si", {})
    invariants = record.get("invariants", {})
    idempotency = record.get("idempotency", {})
    if (not all(isinstance(value, dict) for value in (si, invariants, idempotency)) or
            any(type(si.get(key)) is not int or si[key] < 0 for key in (
                "numerator_stale", "denominator_decidable_population")) or
            type(idempotency.get("residual_active_satisfying_predicate")) is not int or
            type(invariants.get("stale_outside_decidable_hubs")) is not int):
        raise Refused("E-4 전이 기록의 SI·멱등·보존 계수 형식이 다르다")
    if si.get("numerator_stale") != plan["transition"]["stale_total"] or si.get("si_value") != plan["transition"]["si_value"] or si.get("denominator_decidable_population") != plan["scope"]["population_decidable"]:
        raise Refused("E-4 전이 기록의 SI가 최초 술어 예측과 다르다")
    if idempotency.get("residual_active_satisfying_predicate") != 0 or invariants.get("active_plus_stale_preserved") is not True or invariants.get("stale_outside_decidable_hubs") != 0:
        raise Refused("E-4 전이 기록의 기존 멱등·보존 불변식이 통과하지 않았다")


def attempt(directory: Path, kind: str, ident: dict, live: dict, stats: Path) -> tuple[Path, dict]:
    files = sorted((directory / "attempts").glob(kind + "-*.json"))
    value = {"kind": kind, "started": now(), "identity_sha256": digest(ident), "audit_before": live["audit"],
             "stats_before_sha256": file_hash(stats) if stats.is_file() else None}
    path = directory / "attempts" / f"{kind}-{len(files) + 1:04d}.json"
    immutable(path, value)
    return path, value


def execute_transition(wg: str, ident: dict, state: dict, *, idempotent: bool) -> None:
    directory, plan = load_plan(wg, ident)
    require_done(state, wg, "supersession" if idempotent else "prepare_contract")
    first_path = directory / "first_transition.json"
    receipt_path = directory / ("idempotent_transition.json" if idempotent else "first_transition.json")
    if idempotent and not first_path.is_file():
        raise Refused("E-4 첫 전이 검증 기록 보존이 먼저다")
    m01 = module(wg, "01", measure=False)
    live = measure_scope(m01)
    within_plan(plan, live, completed=idempotent or receipt_path.exists())
    if receipt_path.exists():
        stored = read(receipt_path)
        if stored.get("identity_sha256") != digest(ident) or stored.get("plan_sha256") != digest(plan):
            raise Refused("E-4 기존 전이 검증 기록 신원이 다르다")
        valid_record(stored["record"], plan, idempotent=idempotent)
        if idempotent and stored.get("record_sha256") != file_hash(m01.STATS_PATH):
            raise Refused("E-4 멱등 통계가 보존 검증 기록과 다르다")
        return
    kind = "verify" if idempotent else "transition"
    attempts = sorted((directory / "attempts").glob(kind + "-*.json"))
    if not attempts and m01.STATS_PATH.exists() and (not idempotent or file_hash(m01.STATS_PATH) != read(first_path)["record_sha256"]):
        raise Refused("E-4 시도 검증 기록 없는 기존 전이 통계를 덮어쓰지 않는다")
    recovered = False
    if attempts and m01.STATS_PATH.is_file():
        prior_attempt = read(attempts[-1])
        try:
            recorded = read(m01.STATS_PATH)
        except (ValueError, UnicodeError):
            # 부분 JSON은 시도 기록이 있는 경우만 SHA와 원문을 별도 불변 보존한다.
            immutable(directory / "attempts" / (kind + "-partial-" + file_hash(m01.STATS_PATH) + ".receipt"),
                      {"sha256": file_hash(m01.STATS_PATH), "bytes_hex": m01.STATS_PATH.read_bytes().hex()})
        else:
            if file_hash(m01.STATS_PATH) != prior_attempt.get("stats_before_sha256") and recorded.get("run_ts", "") >= prior_attempt["started"][:19]:
                valid_record(recorded, plan, idempotent=idempotent)
                if recorded.get("audit_before") != prior_attempt["audit_before"]:
                    raise Refused("E-4 중단 복구 통계의 사전 감사가 시도 검증 기록과 다르다")
                within_plan(plan, live, completed=True)
                recovered = True
    if not recovered:
        _, started_attempt = attempt(directory, kind, ident, live, m01.STATS_PATH)
        m01.main([])  # 기존 scope·전이·보존·멱등 predicate를 그대로 실행한다.
        recorded = read(m01.STATS_PATH)
        valid_record(recorded, plan, idempotent=idempotent)
        if recorded.get("audit_before") != started_attempt["audit_before"]:
            raise Refused("E-4 전이 직전 감사가 시도 검증 기록과 다르다")
        within_plan(plan, measure_scope(m01), completed=True)
    receipt = {"identity_sha256": digest(ident), "plan_sha256": digest(plan),
               "initial_audit": plan["audit_before"], "record_sha256": file_hash(m01.STATS_PATH),
               "record": recorded, "record_bytes_hex": m01.STATS_PATH.read_bytes().hex(),
               "attempts": {relative_file(ROOT, p): file_hash(p) for p in sorted((directory / "attempts").glob(kind + "-*.json"))}}
    if idempotent:
        first = read(first_path)
        valid_record(first["record"], plan, idempotent=False)
        receipt["first_transition_sha256"] = file_hash(first_path)
    immutable(receipt_path, receipt)
    print(f"E4_{'IDEMPOTENT' if idempotent else 'TRANSITIONED'} {wg} recovered={recovered}")


def measurements(wg: str, m01, live: dict) -> tuple[dict, dict]:
    audit, audit_meta = m01.measure_audit(live["audit"])
    qdrant, q_meta = qdrant_counts(wg)
    tds, t_meta = module(wg, "02").measure_tds_section()
    sci, s_meta = module(wg, "03").measure_sci_section()
    ccr, c_meta = module(wg, "04").measure_ccr_section()
    manifest, manifest_meta = contract.measure_manifest_section(module(wg, "05"))
    if audit["stored"] != live["audit"] or audit["live"] != live["audit"]:
        raise Refused("E-4 실측 감사가 멱등 전이 직후 감사와 다르다")
    if tds["points"] != qdrant["ts_sections_points"] or ccr["ts_points"] != tds["points"] or sci["points"] != qdrant["email_chunks_points"]:
        raise Refused("E-4 독립 측정의 컬렉션 point 수가 다르다")
    if sci["channels"]["easy"]["edges"] != live["scope"]["population"] or sum(sci["easy_states"].values()) != live["scope"]["population"]:
        raise Refused("E-4 SCI와 전이 스코프의 모집단이 다르다")
    if any(ccr["states"].get(key, 0) != live["audit"][key] for key in ("active", "stale", "candidate")):
        raise Refused("E-4 CCR 상태 계수와 보존 감사가 다르다")
    contract.check_manifest_audit(manifest, live["audit"])
    if any(manifest["audit"]["candidate_channels"].get(ch, 0) != sci["channels"][ch]["edges"]
           for ch in contract.SEM_CHANNELS):
        raise Refused("E-4 manifest 측정과 SCI 의미 채널 계수가 다르다")
    audit["manifest"] = manifest
    audit_meta["manifest"] = manifest_meta
    after = measure_scope(m01)
    q_after, _ = qdrant_counts(wg)
    if any(after[key] != live[key] for key in ("scope", "transition", "audit")) or q_after != qdrant:
        raise Refused("E-4 독립 측정 사이에 스코프·상태·컬렉션 수가 바뀌었다")
    return ({"audit": audit, "qdrant": qdrant, "tds": tds, "sci": sci, "ccr": ccr},
            {"audit": audit_meta, "qdrant": q_meta, "tds": t_meta, "sci": s_meta, "ccr": c_meta})


def seal(wg: str, ident: dict, state: dict) -> None:
    directory, plan = load_plan(wg, ident)
    require_done(state, wg, "verify_supersession")
    m01 = module(wg, "01")
    first = read(directory / "first_transition.json")
    verified = read(directory / "idempotent_transition.json")
    if read(phase4(wg) / "cq_test_dataset.json") != dataset():
        raise Refused("E-4 CQ 데이터가 수동 설정과 다르다")
    for record, verify in ((first, False), (verified, True)):
        if record.get("identity_sha256") != digest(ident) or record.get("plan_sha256") != digest(plan):
            raise Refused("E-4 최초·멱등 전이 검증 기록 신원이 다르다")
        valid_record(record["record"], plan, idempotent=verify)
        raw = bytes.fromhex(record["record_bytes_hex"])
        if hashlib.sha256(raw).hexdigest() != record.get("record_sha256") or json.loads(raw) != record["record"]:
            raise Refused("E-4 보존 통계의 원문 SHA와 값이 다르다")
        if record.get("initial_audit") != plan["audit_before"] or any(
                file_hash(ROOT / name) != checksum for name, checksum in record.get("attempts", {}).items()):
            raise Refused("E-4 최초 사전 감사 또는 시도 검증 기록 SHA가 다르다")
    if verified.get("first_transition_sha256") != file_hash(directory / "first_transition.json") or verified.get("record_sha256") != file_hash(m01.STATS_PATH):
        raise Refused("E-4 최초·멱등 검증 기록 연결 또는 실제 통계 SHA가 다르다")
    live = measure_scope(m01)
    within_plan(plan, live, completed=True)
    values, meta = measurements(wg, m01, live)
    # 측정 중 서비스·원문의 식별정보가 바뀌면 검사 기준 저장을 중단한다.
    confirmed, _ = identity(wg)
    if ident != confirmed:
        raise Refused("E-4 독립 측정 도중 원문·DB 신원이 바뀌었다")
    provenance = {"kind": "fresh_initial_seal", "identity_sha256": digest(ident),
                  "plan_sha256": digest(plan), "first_transition_sha256": file_hash(directory / "first_transition.json"),
                  "idempotent_transition_sha256": file_hash(directory / "idempotent_transition.json"), "measure": meta}
    target = directory / contract.CONTRACT_NAME
    document = contract.load(wg, target)
    if len(document["ratifications"]) == 1:
        contract.append_ratification(wg, values, ratified_run=ident["build_id"],
                                     basis="최초 전이와 독립 멱등 검증 뒤 읽기 전용 실제 계수 측정; 기존 10 blocking CQ는 이후 실행",
                                     provenance=provenance, path=target)
    else:
        entry = document["ratifications"][1]
        if entry.get("sections") != values or entry.get("provenance") != provenance:
            raise Refused("E-4 저장된 최초 측정값 또는 근거가 현재 값과 다릅니다. 기존 기록을 유지합니다")
    if {sec for rec in contract.load(wg, target)["ratifications"] for sec in rec["sections"]} != SECTIONS:
        raise Refused("E-4 검사 기준에 scope·transition·audit·qdrant·tds·sci·ccr 7개 항목이 모두 필요합니다")
    immutable(directory / "sealed.json", {"identity_sha256": digest(ident),
              "contract_sha256": file_hash(target), "sections": sorted(SECTIONS),
              "cq_dataset_sha256": file_hash(phase4(wg) / "cq_test_dataset.json")})
    print(f"E4_SEALED {wg} sections=7 cq_pending=10")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--wg", choices=[f"RAN{i}" for i in range(1, 6)], required=True)
    parser.add_argument("--phase", choices=("prepare", "transition", "verify", "seal"), required=True)
    args = parser.parse_args(argv)
    try:
        with bootstrap_lock(ROOT):
            wg_dir(args.wg)
            ident, state = identity(args.wg)
            if args.phase == "prepare":
                prepare(args.wg, ident, state)
            elif args.phase == "seal":
                seal(args.wg, ident, state)
            else:
                execute_transition(args.wg, ident, state, idempotent=args.phase == "verify")
    except (Refused, OSError, ValueError, KeyError, TypeError) as exc:
        # 네트워크 오류 문자열에 접속 정보가 섞일 수 있어 알려진 계약 거절만 출력한다.
        print("[ABORT] " + (str(exc) if isinstance(exc, Refused) else type(exc).__name__), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
