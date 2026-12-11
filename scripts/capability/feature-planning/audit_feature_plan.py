#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feature-planning 케이스의 산출물 계약을 검사하고 등록된 게이트를 실행한다.

미완 마커, 본문 해시, 레이어별 필수 항목, 선언된 레이어 목록과 근거 상태 표기를 검사한다.
게이트 목록은 rule_registry.yaml에서 읽고 명령별 실행 결과를 규칙별 판정 행에 기록한다.
blocking FAIL이 있으면 exit 1이다. 대상 케이스가 0건이면 이를 출력하고 exit 0으로 종료한다.
축 목록은 layer_axis_map.yaml, 섹션 계약은 step_5_synthesis.md를 따른다.

## Changelog
- 1.0.0: 미완 마커·본문 해시·축 섹션 계약과 레지스트리 게이트 실행 추가.
- 1.1.0: 역할 챕터와 독자용 판정 표기를 지원하고 레이어 id 집합을 대조.
- 1.2.0: 산출물 파싱을 plan_doc에 위임.
- 1.3.0: bounds_probes를 포함한 회수 기록 스키마 3 지원.
- 1.4.0: 같은 명령의 실행 결과를 재사용하며 규칙별 판정 행은 유지.
  당시 규칙 35건이 명령 12개를 참조해 발생한 중복 실행 23회를 정리.
- 1.5.0: 정적 도달성 검사를 게이트 실행 스위치와 독립적으로 수행."""
from __future__ import annotations

__version__ = "1.5.0"

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common  # noqa: E402
import plan_doc  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"
REGISTRY_PATH = PROJECT_ROOT / "docs/capability/feature-planning/flywheel/lessons/rule_registry.yaml"
SECTION_DOCTRINE_PATH = PROJECT_ROOT / "docs/capability/feature-planning/steps/step_5_synthesis.md"

SCOPE_NAME = plan_doc.SCOPE_NAME
PLAN_NAME = plan_doc.PLAN_NAME
LEDGER_NAME = plan_doc.LEDGER_NAME
LOG_NAME = plan_doc.LOG_NAME
CASE_FILES = (SCOPE_NAME, PLAN_NAME, LEDGER_NAME, LOG_NAME)
SUPPORTED_LOG_SCHEMAS = (3, 4)  # 이 게이트가 실제로 돌려 본 회수 로그 스키마
# 생성기 상수(`synthesize.LOG_SCHEMA_VERSION`)와 별도로 지원 스키마를 선언한다.
# 새 스키마의 입력을 이 게이트로 검증한 뒤 목록에 추가한다.
# 스키마 4는 3에 회수 채널(`definition_sites`)을 추가했으며 이 게이트가 읽는 필드는 같다.

BLOCKING_TOKEN = "FEATURE-PLAN-AUDIT"

# 산출물이 열린다는 사실만 확인하는 전제 검사 접두. 케이스 내용 판정으로 세지 않는다.
PRECONDITION_FAMILY = "artifact"

# 산출물 문법 상수는 공용 파서가 정본이다. 여기서 다시 선언하면 한쪽만 고쳐진 채 갈린다.
UNFILLED_RE = plan_doc.UNFILLED_RE
H3_RE = plan_doc.H3_RE
AXIS_ID_RE = plan_doc.AXIS_ID_RE
SUBHEAD_RE = plan_doc.SUBHEAD_RE
DOCTRINE_LABEL_RE = plan_doc.DOCTRINE_LABEL_RE


# ---------------------------------------------------------------------------
# SoT 파생값
# ---------------------------------------------------------------------------

doctrine_labels = plan_doc.doctrine_labels


def registry_gates() -> list:
    """레지스트리가 `enforced` 로 공시한 규칙의 (규칙 id, 게이트 경로, 토큰)."""
    if not REGISTRY_PATH.is_file():
        return []
    try:
        reg = yaml.safe_load(REGISTRY_PATH.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError, UnicodeDecodeError):
        return []
    out = []
    for rule in (reg.get("rules") or []):
        if not isinstance(rule, dict) or str(rule.get("status") or "") != "enforced":
            continue
        rels = [str(x).strip() for x in (rule.get("gate_paths") or []) if str(x).strip()]
        one = str(rule.get("gate_path") or "").strip()
        if one and one not in rels:
            rels.insert(0, one)
        for rel in rels:
            out.append((str(rule.get("id") or "?"), PROJECT_ROOT / rel,
                        str(rule.get("blocking_token") or "")))
    return out


# --case-dir를 받는 게이트 파일은 enforced 규칙의 gate_path/gate_paths에 등록되어야 한다.
# 다른 러너의 별도 실행 여부와 관계없이 이 감사에서 호출할 수 있는지 정적으로 대조한다.
CASE_GATE_GLOB = "check_feature_*.py"
CASE_DIR_FLAG = "--case-dir"


def check_gate_reachability() -> tuple:
    """--case-dir를 받는 게이트 파일이 enforced 규칙에 등록되었는지 검사한다."""
    name = "gate.registry_reaches_case_gates"
    here = Path(__file__).resolve().parent
    scripts = sorted(here.glob(CASE_GATE_GLOB))
    if not scripts:
        return (name, "blocking", "SKIP",
                f"{CASE_GATE_GLOB} 게이트 파일 0건 — 대조 대상 없음(SKIP)")
    reached = {p.resolve() for _rid, p, _t in registry_gates()}
    orphan = []
    unreadable = []
    case_gates = 0
    for f in scripts:
        try:
            if CASE_DIR_FLAG not in f.read_text(encoding="utf-8"):
                continue          # 케이스를 받지 않는 게이트는 이 감사의 훑기 대상이 아니다
        except (OSError, UnicodeDecodeError) as exc:
            unreadable.append(f"{f.name}: {exc}")
            continue
        case_gates += 1
        if f.resolve() not in reached:
            orphan.append(f.name)
    if unreadable:
        return (name, "blocking", "FAIL",
                f"게이트 소스를 읽지 못해 도달성을 확인하지 못한 파일 {len(unreadable)}건 "
                f"({' · '.join(unreadable)})")
    if orphan:
        return (name, "blocking", "FAIL",
                f"등재의 enforced 규칙이 부르지 않는 케이스 게이트 {len(orphan)}건 "
                f"({' · '.join(orphan)}) — 러너가 따로 부르더라도 이 감사는 그 검사를 "
                f"케이스에 돌리지 않았다. 돌지 않은 검사를 통과로 세지 않는다")
    if not case_gates:
        return (name, "blocking", "SKIP", "케이스를 받는 게이트 0건 — 대조 대상 없음(SKIP)")
    return (name, "blocking", "PASS",
            f"케이스를 받는 게이트 {case_gates}건 전부 enforced 규칙에서 닿는다")


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s))


def _rel(p: Path) -> str:
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


# ---------------------------------------------------------------------------
# 산출물 읽기 — 공용 파서에 위임한다
# ---------------------------------------------------------------------------

# 감사기와 개별 게이트가 같은 Markdown 구조를 읽도록 공통 plan_doc 파서를 사용한다.
# 판정 줄·소절·항목 라벨을 서로 다르게 파싱해 검사 대상이 누락되는 문제를 줄인다.
verdict_label = plan_doc.verdict_label
verdict_surfaces = plan_doc.verdict_surfaces
verdict_re = plan_doc.verdict_re
axis_sections = plan_doc.axis_sections
section_labels = plan_doc.section_labels


# ---------------------------------------------------------------------------
# 검사
# ---------------------------------------------------------------------------

def check_case(case_dir: Path) -> list:
    out: list = []
    missing = [n for n in CASE_FILES if not (case_dir / n).is_file()]
    out.append(("artifact.case_files", "blocking", "FAIL" if missing else "PASS",
                f"필수 산출물 결손: {', '.join(missing)}" if missing
                else f"산출물 {len(CASE_FILES)}종 실재"))
    if PLAN_NAME in missing or LOG_NAME in missing:
        return out

    log_path, plan_path = case_dir / LOG_NAME, case_dir / PLAN_NAME
    try:
        log = json.loads(log_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
        out.append(("artifact.retrieval_log", "blocking", "FAIL", f"{LOG_NAME} 파싱 실패: {e}"))
        return out
    if not isinstance(log, dict):
        out.append(("artifact.retrieval_log", "blocking", "FAIL", f"{LOG_NAME}은 JSON 객체여야 한다"))
        return out
    ver = log.get("schema_version")
    out.append(("artifact.retrieval_log", "blocking",
                "PASS" if ver in SUPPORTED_LOG_SCHEMAS else "FAIL",
                f"{LOG_NAME} schema_version={ver}" if ver in SUPPORTED_LOG_SCHEMAS
                else f"지원 밖 schema_version={ver} (지원 {SUPPORTED_LOG_SCHEMAS})"))

    try:
        pages = {name: (case_dir / name).read_text(encoding="utf-8")
                 for name in CASE_FILES if name != LOG_NAME and name not in missing}
    except (OSError, ValueError) as exc:
        out[0] = ("artifact.case_files", "blocking", "FAIL", f"산출물을 읽지 못함: {exc}")
        return out
    plan_text = pages[PLAN_NAME]
    if "evidence_workflows" in log:
        try:
            from synthesize import verify_render_binding
            verify_render_binding(case_dir, log)
            sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))
            from common.evidence_workflow import verify_registered
            verify_registered(log["evidence_workflows"], plan_path, root=PROJECT_ROOT)
            out.append(("case.evidence_workflow", "blocking", "PASS", "현재 기획과 운영 검토 실행 기록이 일치한다"))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            out.append(("case.evidence_workflow", "blocking", "FAIL", str(exc)))

    # (1) 채우지 않은 자리 — 케이스 4파일 전체를 본다.
    unfilled = []
    for name, text in pages.items():
        for i, ln in enumerate(text.splitlines(), 1):
            for m in UNFILLED_RE.findall(ln):
                unfilled.append(f"{name}:{i} {m}")
    out.append(("case.unfilled_marker", "blocking", "FAIL" if unfilled else "PASS",
                f"미완 자리 {len(unfilled)}건 잔존: {'; '.join(unfilled[:3])}"
                f"{' …' if len(unfilled) > 3 else ''}" if unfilled
                else "본문에 미완 마커 0건"))

    # (2) 닫힌 뒤 손보수 — 로그의 해시가 지금 본문을 표상하는가(§0.6 동종 검사).
    digest = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    recorded = (log.get("provenance") or {}).get("answer_sha256")
    if not recorded:
        out.append(("case.hand_patch", "blocking", "SKIP",
                    f"{LOG_NAME} provenance.answer_sha256 미기록 — 케이스가 아직 닫히지 않았다. "
                    f"본문 해시 대조는 수행되지 않았다(무결성 근거 아님)."))
    else:
        ok = str(recorded) == digest
        out.append(("case.hand_patch", "blocking", "PASS" if ok else "FAIL",
                    f"본문 해시 일치 ({digest[:16]}…)" if ok
                    else f"본문 해시 불일치 — 기록 {str(recorded)[:16]}… vs 실제 {digest[:16]}… "
                         f"닫은 뒤 본문이 바뀌었다. 유일한 수정 경로는 재생성이다."))

    # (3) 근거 상태 표기 — 본문의 말이 독자 어휘 선언 안의 말인가.
    #     선언을 못 읽으면 소절 자체를 못 세므로, 아래 소절 검사보다 먼저 판정한다.
    secs = axis_sections(plan_text)
    surfaces = verdict_surfaces()
    if not verdict_label() or not surfaces:
        out.append(("doctrine.verdict_surface", "blocking", "SKIP",
                    f"독자 어휘 선언을 읽지 못했다: {_rel(planning_common.AXIS_MAP_PATH)} "
                    f"audience_vocabulary — 근거 상태 줄을 문법으로 인식할 수 없어 "
                    f"레이어 소절 검사를 수행하지 않았다(무검증)."))
    else:
        stray = [f"{s['title']}: {s['surface']}" for s in secs if not s["verdict"]]
        out.append(("doctrine.verdict_surface", "blocking", "FAIL" if stray else "PASS",
                    f"선언에 없는 근거 상태 표기 {len(stray)}건: {'; '.join(stray[:3])} — "
                    f"표기가 판정을 표상하지 않는다(선언 표기 {len(surfaces)}종)" if stray
                    else f"소절 {len(secs)}건의 근거 상태 표기 전부 선언 안의 말 "
                         f"({len(surfaces)}종)"))

    # (4) 레이어 소절 계약 — 레이어 id 집합과 항목 수를 SoT 로 대조한다.
    #     같은 레이어가 두 역할 챕터에 서는 것은 정상이라(document_skeleton) 개수가 아니라
    #     집합으로 본다. 개수로 보면 정상 중복이 FAIL 이 되고, 그 FAIL 을 끄면 결손이 숨는다.
    try:
        labels = doctrine_labels()
    except (OSError, ValueError) as exc:
        out.append(("case.axis_section_contract", "blocking", "FAIL", f"섹션 계약을 읽지 못함: {exc}"))
        return out
    declared = set(planning_common.axis_ids())
    seen = {s["axis_id"] for s in secs if s["axis_id"]}
    untitled = [s["title"] for s in secs if not s["axis_id"]]
    if not labels:
        out.append(("case.axis_section_contract", "blocking", "SKIP",
                    f"섹션 계약 SoT 를 읽지 못했다: {_rel(SECTION_DOCTRINE_PATH)} — 대조 불가"))
    elif not secs:
        out.append(("case.axis_section_contract", "blocking", "FAIL",
                    f"근거 상태 줄을 가진 레이어 소절 0건 — 레이어 SoT 는 {len(declared)}건이다. "
                    f"소절을 인식하지 못하면 소절 대상 검사가 전부 조용히 통과한다."))
    else:
        miss = sorted(declared - seen)
        extra = sorted(seen - declared)
        if miss or extra or untitled:
            bits = []
            if miss:
                bits.append(f"SoT 에 있는데 소절 없음: {', '.join(miss)}")
            if extra:
                bits.append(f"SoT 에 없는 레이어 id: {', '.join(extra)}")
            if untitled:
                bits.append(f"헤딩에 레이어 id 없음: {'; '.join(untitled[:2])}")
            out.append(("case.axis_section_contract", "blocking", "FAIL",
                        " / ".join(bits) + " — 결손 레이어를 목록에서 빼면 독자가 "
                        "'빠진 레이어'와 구분하지 못한다."))
        else:
            thin = [f"{s['title']}({len(section_labels(s['body']))}/{len(labels)})"
                    for s in secs if len(section_labels(s["body"])) < len(labels)]
            dup = len(secs) - len(seen)
            out.append(("case.axis_section_contract", "blocking", "FAIL" if thin else "PASS",
                        f"항목 결손 소절 {len(thin)}건: {', '.join(thin[:4])}" if thin
                        else f"레이어 {len(seen)}종 전부 소절 실재 · 소절 {len(secs)}건"
                             f"(역할 챕터 중복 {dup}건) 전부 계약 항목 {len(labels)}개 유지"))

    # (5) 계약 라벨의 이름 대응 — 문구 축약은 허용, 항목 소실은 잡는다.
    if labels and secs:
        present = {_norm(x) for s in secs for x in section_labels(s["body"])}
        orphan = [lab for lab in labels
                  if not any(_norm(lab) in p or p in _norm(lab) for p in present)]
        out.append(("doctrine.section_label_parity", "advisory", "FAIL" if orphan else "PASS",
                    f"SoT 항목이 본문에 대응 라벨 없음: {', '.join(orphan)}" if orphan
                    else f"SoT 항목 {len(labels)}개 전부 본문 라벨과 대응"))
    return out


def run_gates(case_dir: Path | None) -> list:
    """레지스트리에 등록된 게이트 명령을 실행하고 규칙별 종료 코드와 요약을 반환한다."""
    out: list = []
    gates = registry_gates()
    if not gates:
        return [("gate.registry", "blocking", "SKIP",
                 f"{_rel(REGISTRY_PATH)} 에서 enforced 규칙을 읽지 못했다 — 게이트 미실행")]
    # 여러 규칙이 같은 명령을 참조하면 한 번만 실행하고 결과를 공유한다.
    # 판정 행은 규칙마다 남기며, 명령 인자가 다르면 별도로 실행한다.
    ran: dict = {}
    for rule_id, path, token in gates:
        name = f"gate.{path.stem}"
        if not path.is_file():
            out.append((name, "blocking", "FAIL",
                        f"{rule_id} 이 enforced 로 공시했는데 게이트 파일 부재: {_rel(path)}"))
            continue
        # 이 감사를 띄운 인터프리터로 게이트를 돌린다. `python3` 글자는 PATH 가 고른 다른 인터프리터일 수 있다.
        cmd = [sys.executable, str(path)]
        if case_dir is not None:
            cmd += ["--case-dir", str(case_dir)]
        key = tuple(cmd)
        if key not in ran:
            proc = subprocess.run(cmd, capture_output=True, text=True)
            tail = (proc.stdout or "").strip().splitlines()
            summary = next((ln for ln in reversed(tail) if ln.startswith("[요약]")), "")
            ran[key] = (proc.returncode, summary)
        rc, summary = ran[key]
        out.append((name, "blocking", "PASS" if rc == 0 else "FAIL",
                    f"{rule_id} exit={rc}"
                    f"{' ' + token if rc else ''} — {summary or '요약 줄 없음'}"))
    return out


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

# 계약 산출물이 하나라도 있는 디렉토리는 케이스로 검사한다.
# 상위 묶음 디렉토리는 하위 케이스를 순회하며, 하위 케이스가 없으면 해당 디렉토리 자체를
# 반환한다. 필수 파일이 누락되거나 손상된 디렉토리도 감사 대상에서 빠지지 않게 한다.
_walk_cases = planning_common.walk_case_dirs

def iter_cases(case_dir: str | None) -> list:
    if case_dir:
        return [Path(case_dir).resolve()]
    if not CASES_ROOT.is_dir():
        return []
    return _walk_cases(CASES_ROOT)


def adjudicated(rows: list) -> int:
    return sum(1 for check, tier, status, _ in rows
               if tier == "blocking" and status in ("PASS", "FAIL")
               and str(check).split(".", 1)[0] != PRECONDITION_FAMILY)


def main() -> int:
    ap = argparse.ArgumentParser(description="feature-planning 케이스 감사기")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    ap.add_argument("--no-gates", action="store_true",
                    help="레지스트리 게이트의 **실행**만 생략(도달성 대조는 그대로 한다)")
    ap.add_argument("--json", dest="json_out", help="결함 목록을 JSON 으로 저장할 경로")
    args = ap.parse_args()

    print(f"=== audit_feature_plan v{__version__} ===")
    print(f"축 SoT   : {_rel(planning_common.AXIS_MAP_PATH)} (축 {len(planning_common.axis_ids())}건)")
    try:
        labels = doctrine_labels()
    except (OSError, ValueError) as exc:
        print(f"[FAIL] blocking (sources)/case.axis_section_contract — 섹션 계약을 읽지 못함: {exc}")
        return 1
    print(f"섹션 SoT : {_rel(SECTION_DOCTRINE_PATH)} (항목 {len(labels)}개)")
    print(f"규칙 SoT : {_rel(REGISTRY_PATH)} (enforced {len(registry_gates())}건)")

    cases = iter_cases(args.case_dir)
    if not cases:
        print(f"[SKIP] blocking  (전체) — 검사 대상 없음(SKIP): {_rel(CASES_ROOT)} 케이스 0건. "
              f"이 실행은 아무것도 검증하지 않았다(무결성 근거 아님).")
        print("\n[요약] 케이스 0건 / 검사 0건 — 검사 대상 없음(SKIP), exit 0")
        return 0

    tally: list = []
    records: list = []
    for cd in cases:
        label = planning_common.case_label(cd)
        print(f"\n--- case: {label} ---")
        rows = check_case(cd) if cd.is_dir() else [
            ("artifact.case_files", "blocking", "FAIL", f"디렉토리 부재: {cd}")]
        if cd.is_dir():
            rows.insert(0, planning_common.name_resolution_row(cd))
        for check, tier, status, detail in rows:
            print(f"[{status}] {tier:<8s} {label}/{check} — {detail}")
            tally.append((tier, status))
            records.append({"case": label, "check": check, "tier": tier,
                            "status": status, "detail": detail})
        if not any(t == "blocking" and s == "FAIL" for _, t, s, _ in rows) and not adjudicated(rows):
            print(f"[FAIL] blocking  {label}/case.nothing_adjudicated — "
                  f"blocking 검사가 전부 SKIP 이거나 산출물 존재 확인뿐 — 무검증은 통과가 아니다.")
            tally.append(("blocking", "FAIL"))
            records.append({"case": label, "check": "case.nothing_adjudicated",
                            "tier": "blocking", "status": "FAIL", "detail": "무검증"})

    # 도달성 검사는 게이트 파일과 레지스트리 등록을 정적으로 대조하며 게이트를 실행하지 않는다.
    # --no-gates는 명령 실행만 생략한다. 등록되지 않은 게이트는 이 옵션과 관계없이 검사한다.
    print("\n--- 레지스트리 ---")
    registry_rows = [check_gate_reachability()]
    if not args.no_gates:
        registry_rows += run_gates(Path(args.case_dir) if args.case_dir else None)
    for check, tier, status, detail in registry_rows:
        print(f"[{status}] {tier:<8s} (registry)/{check} — {detail}")
        tally.append((tier, status))
        records.append({"case": "(registry)", "check": check, "tier": tier,
                        "status": status, "detail": detail})

    blocking_fail = sum(1 for t, s in tally if t == "blocking" and s == "FAIL")
    adv_fail = sum(1 for t, s in tally if t == "advisory" and s == "FAIL")
    print(f"\n[요약] 케이스 {len(cases)}건 / 검사 {len(tally)}건 — "
          f"PASS {sum(1 for _, s in tally if s == 'PASS')}, "
          f"FAIL {blocking_fail + adv_fail} (blocking {blocking_fail} / advisory {adv_fail}), "
          f"SKIP {sum(1 for _, s in tally if s == 'SKIP')}")
    if args.json_out:
        planning_common.write_json(Path(args.json_out), {
            "tool": "audit_feature_plan", "version": __version__, "records": records})
        print(f"[JSON] {args.json_out}")
    if blocking_fail:
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL {blocking_fail}건, exit 1")
    return 1 if blocking_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
