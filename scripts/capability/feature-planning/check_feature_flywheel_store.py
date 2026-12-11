#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feature-planning flywheel 저장소 정합 게이트.

저장소(taxonomy · patterns · fix_recipes · antipatterns · stats · rule_registry)의
항목 수, 상호 참조, 규칙과 검사 도구의 연결을 확인합니다. `enforced`로 선언된
규칙은 게이트 파일과 러너 소스의 등록 정보를 대조합니다.

이 게이트는 저장소의 내부 정합을 검사합니다. 케이스 산출물은 `--case-dir`를 받는
케이스 게이트와 `audit_feature_plan.py`에서 검사합니다. 검사 도구의 등록 목록은
`scripts/common/data-integrity/run_all_integrity_checks.py`를 기준으로 합니다.

번호공간 격리를 함께 봅니다. 이 트랙은 `FP-` 접두 번호공간을 쓰고 답변 트랙(R/P-/FR-)과
분리돼 있습니다. 두 공간이 섞이면 같은 번호가 서로 다른 규칙을 가리키게 되므로, 답변 트랙
번호는 산문(note·description)에서 이력으로만 언급될 수 있고 id·참조 자리에는 들어올 수
없습니다.

규약
- exit code 0 = PASS(게이트 공통). blocking FAIL 이 하나라도 있으면 exit 1.
- `--case-dir` 는 러너·감사기와의 호출 호환을 위해 받기만 하고 쓰지 않습니다. 이 게이트의
  대상은 케이스가 아니라 저장소 한 벌입니다.

## Changelog
- 1.0.0: 신설. 파일 실재 · id 형식/유일성 · 참조 무결성 · taxonomy↔registry 대응 ·
  카운터 · doctrine-enforcement 짝 · 번호공간 격리 · 사이클 기록.
- 1.1.0: 판정 행 표와 코드의 대응을 붙듭니다. 프로세스 문서는 "게이트를 고칠 때는 이
  표도 같은 커밋에서 갱신합니다" 라고 적어 두었으나 그 문장을 붙드는 것이 없었고, 표는
  실제 blocking 행의 절반 남짓만 싣고 게이트 한 종이 통째로 빠진 채 남아 있었습니다.
  세는 자리(게이트 소스 AST)와 대조 자리(손으로 적은 문서)가 갈려 있어야 이 판정이
  "옮겨 적었는가" 로 무너지지 않습니다(FP-R25).
- 1.2.0: 카운터 대조를 상태별 내역(`recipes_by_status`)까지 넓혔습니다. 총계는 대조되고
  내역은 대조되지 않아, 총계가 맞는 동안 내역의 한 칸이 어긋나도 표면에 흔적이 남지
  않았습니다 — 실제로 enforced 칸이 실측보다 하나 적은 채 지나갔습니다. 판정 단위(총계)가
  선언 단위(상태별 내역)를 덮은 자리입니다(FP-R21). 선언에 없는 상태가 실측에 있으면
  그것도 냅니다. 내역 자체가 선언에 없으면 대조하지 않습니다.
- 1.3.0: `contract.figures_current` 를 더했습니다. 게이트 소스에서 다시 센 판정 행 계수를
  저장소 선언(`stats.cumulative.gate_rows`) 한 자리와 대조합니다. 이 판은 코드에는 섰으나
  이 이력에는 적히지 않은 채 남아 있었고, 아래 1.4.0 이 세운 검사가 그 사실을 처음
  드러냈습니다(경위 = fp-cycle-02 `defect-fix-log.md` §11.3).
- 1.4.0: 두 행을 더했습니다. `store.cycle_registered` 는 기록 디렉토리가 있는데 등재에서 빠진
  사이클을 냅니다 — 종전 `check_cycles` 는 등재된 것에서 디렉토리를 찾는 한 방향만 보아,
  등재가 통째로 빠진 회전은 셀 대상 자체가 없어 조용했습니다. `contract.gate_version_current`
  는 모듈이 선언한 `__version__` 과 그 모듈이 적은 이력의 최신 항목을 맞댑니다 — 같은 사건을
  두 자리에 적어 두고 한쪽만 손대는 자리를 잡습니다(FP-R22 의 갈래). 이 검사를 세우자
  이 파일을 포함해 네 모듈이 어긋난 채였습니다.
- 1.5.0: `store.evidence_paths` 를 더했습니다. 패턴의 `affected_components` 와 레시피
  layer 의 `location` 은 결함·처방의 자리를 경로로 적는데, 그 대상이 지워져도 저장소는
  내부적으로 정합한 채라 종전 검사가 전부 녹색이었고 문서 참조 게이트는 `*.md` 만 훑어
  yaml 안의 이 자리를 본 적이 없었습니다. 케이스 트리 하나를 지우는 것으로 인용이 조용히
  고아가 되는 부류입니다. 이 검사를 세우자 트랙 루트 기준으로 줄여 적어 해소되지 않던
  인용 셋이 함께 드러났습니다(CLAUDE.md §5.6).
"""
from __future__ import annotations

__version__ = "1.5.0"

import argparse
import ast
from collections import Counter
import re
import sys
from pathlib import Path

import yaml

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import count_gate_rows  # noqa: E402

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

FLYWHEEL = PROJECT_ROOT / "docs/capability/feature-planning/flywheel"
LESSONS = FLYWHEEL / "lessons"
CYCLES = FLYWHEEL / "cycles"
PROCESS_DOC = PROJECT_ROOT / "docs/capability/feature-planning/steps/process.md"
ROW_TABLE_SECTION = "게이트별 FAIL 판정"
# 실측으로 도출되는 계수를 저장소가 적어 두는 유일한 자리.
FIGURES_KEY = "gate_rows"

BLOCKING_TOKEN = "FEATURE-FLYWHEEL-STORE"
PRECONDITION_FAMILY = "artifact"

# 이 트랙의 번호공간 표식. `store.number_space_isolation` 이 지키는 경계와 같은 상수다.
TRACK_PREFIX = "FP-"

# 파일 → (항목 리스트 키, 선언 카운터 키). 카운터를 선언하지 않는 파일은 None.
COUNTERS = {
    "taxonomy.yaml": ("categories", "total_categories"),
    "patterns.yaml": ("patterns", "total_patterns"),
    "fix_recipes.yaml": ("recipes", "total_recipes"),
    "antipatterns.yaml": ("antipatterns", "total_antipatterns"),
    "rule_registry.yaml": ("rules", None),
    "stats.yaml": ("cycles", None),
}
STORE_FILES = tuple(COUNTERS)

# (파일, 항목 리스트 키, 종류). 종류가 같은 두 리스트는 같은 번호공간을 공유한다 —
# taxonomy.categories 와 rule_registry.rules 가 같은 규칙을 양쪽에서 부르는 것이 그 예이고,
# 그 대응은 중복이 아니라 요구사항이므로 `store.taxonomy_registry_parity` 가 따로 본다.
GROUPS = (
    ("taxonomy.yaml", "categories", "rule"),
    ("rule_registry.yaml", "rules", "rule"),
    ("patterns.yaml", "patterns", "pattern"),
    ("fix_recipes.yaml", "recipes", "recipe"),
    ("antipatterns.yaml", "antipatterns", "antipattern"),
    ("antipatterns.yaml", "near_misses", "near_miss"),
)

# 참조 필드 → 참조 대상 종류. 산문(note·description)은 표적이 아니다.
REF_FIELDS = {
    "related": "any",
    "root_cause_category": "rule",
    "fix_recipe": "recipe",
    "applies_to_patterns": "pattern",
    "patterns": "pattern",
    "recipes": "recipe",
    "related_recipe": "recipe",
}

# id·참조 자리에 들어오면 안 되는 답변 트랙 번호 형식.
ANSWER_TRACK_ID_RE = re.compile(r"^(R\d+|P-\d+|FR-\d+|AP-\d+|NM-\d+|cycle-\d+)$")

# 결함 위치와 수정 위치를 기록하는 경로 필드.
# `gate_path`/`enforcement_path` 는 `store.doctrine_enforcement_pair` 가 이미 보므로 뺀다.
EVIDENCE_SEP = " · "
# 인용은 경로 뒤에 앵커(`(func)` · `::name` · `§4` · 백틱 심볼 · 산문)를 달고 온다.
# 앵커는 경로가 아니므로 선두의 경로 문자열까지만 취한다.
EVIDENCE_HEAD_RE = re.compile(r"^[A-Za-z0-9_.\-/<>*?~{}]+")
# 자리표·글롭을 포함한 경로 요소가 있으면 그 앞의 경로까지만 판정한다.
EVIDENCE_PLACEHOLDER = frozenset("<>*?~{}")
# 삭제된 경로임을 선언하는 표기. 해당 경로가 여전히 존재하는 경우도 오류로 처리한다.
EVIDENCE_ABSENT_MARK = "(삭제됨)"


def _rel(p: Path) -> str:
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def _items(doc, key: str) -> list:
    v = (doc or {}).get(key)
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _ids(doc, key: str) -> list:
    return [str(x.get("id")) for x in _items(doc, key) if x.get("id")]


def _as_list(v) -> list:
    if v is None:
        return []
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


def load_store() -> tuple:
    docs, missing = {}, []
    for name in STORE_FILES:
        p = LESSONS / name
        try:
            doc = yaml.safe_load(p.read_text(encoding="utf-8"))
            if not isinstance(doc, dict):
                raise ValueError("루트는 객체여야 함")
            primary = COUNTERS[name][0]
            keys = [primary, *(key for file, key, _ in GROUPS if file == name and key != primary)]
            for key in keys:
                # 부속 near_misses는 생략할 수 있으나, 선언했다면 같은 항목 계약을 따른다.
                if key == "near_misses" and key not in doc:
                    continue
                items = doc.get(key)
                if not isinstance(items, list):
                    raise ValueError(f"{key}는 항목 목록이어야 함")
                if any(not isinstance(item, dict)
                       or not isinstance(item.get("id"), str)
                       or not item["id"].strip() for item in items):
                    raise ValueError(f"{key}의 각 항목은 비어 있지 않은 문자열 id를 가진 객체여야 함")
            counter = COUNTERS[name][1]
            if counter is not None and (type(doc.get(counter)) is not int or doc[counter] < 0):
                raise ValueError(f"{counter}는 0 이상의 정수여야 함")
            for key in ("cumulative", "compounding_metrics"):
                if key in doc and not isinstance(doc[key], dict):
                    raise ValueError(f"{key}는 객체여야 함")
                metrics = doc.get(key, {})
                for field, value in metrics.items():
                    if isinstance(field, str) and field.startswith("total_"):
                        if type(value) is not int or value < 0:
                            raise ValueError(f"{key}.{field}는 0 이상의 정수여야 함")
                for field in ("gate_rows", "recipes_by_status", "patterns_by_root_cause",
                              "patterns_by_severity", "patterns_by_cycle"):
                    if field not in metrics:
                        continue
                    values = metrics[field]
                    if (not isinstance(values, dict)
                            or any(not isinstance(k, str) or type(v) is not int or v < 0
                                   for k, v in values.items())):
                        raise ValueError(f"{key}.{field}는 문자열 키와 0 이상 정수 값의 객체여야 함")
            docs[name] = doc
        except (OSError, yaml.YAMLError, UnicodeDecodeError, ValueError) as e:
            missing.append(f"{name}(읽기·형식 오류: {type(e).__name__}: {e})")
    return docs, missing


# ---------------------------------------------------------------------------
# 검사
# ---------------------------------------------------------------------------

def check_ids(docs: dict) -> list:
    bad_prefix, dup_in_list, by_kind = [], [], {}
    for name, key, kind in GROUPS:
        doc = docs.get(name)
        if doc is None:
            continue
        declared = str(doc.get("id_prefix") or "")
        primary = COUNTERS.get(name, (None, None))[0]
        # 파일이 선언한 접두는 그 파일의 주 리스트에만 적용된다. 부속 리스트(near_misses 등)는
        # 자기 접두를 선언하지 않으므로 트랙 표식까지만 요구한다.
        want = declared if (declared and key == primary) else TRACK_PREFIX
        ids = _ids(doc, key)
        bad_prefix += [f"{name}:{key}/{i} (접두 {want} 아님)" for i in ids if not i.startswith(want)]
        dup_in_list += [f"{name}:{key}/{i}" for i, n in sorted(Counter(ids).items()) if n > 1]
        by_kind.setdefault(kind, set()).update(ids)

    # 종류가 다른데 같은 id 를 쓰면 참조가 어느 쪽을 가리키는지 결정 불가능해진다.
    kinds = sorted(by_kind)
    collide = []
    for i, a in enumerate(kinds):
        for b in kinds[i + 1:]:
            collide += [f"{x} ({a}↔{b})" for x in sorted(by_kind[a] & by_kind[b])]

    total = sum(len(v) for v in by_kind.values())
    dup = dup_in_list + collide
    return [
        ("store.id_format", "blocking", "FAIL" if bad_prefix else "PASS",
         f"접두 불일치 {len(bad_prefix)}건: {'; '.join(bad_prefix[:4])}" if bad_prefix
         else f"id {total}건 전부 선언 접두({TRACK_PREFIX}…)와 정합"),
        ("store.id_unique", "blocking", "FAIL" if dup else "PASS",
         f"id 충돌 {len(dup)}건: {'; '.join(dup[:4])}" if dup
         else f"리스트 내 중복 0 · 종류 간 충돌 0 (종류 {len(kinds)}종 / id {total}건)"),
    ]


def _universe(docs: dict) -> dict:
    uni: dict = {}
    for name, key, kind in GROUPS:
        uni.setdefault(kind, set()).update(_ids(docs.get(name), key))
    uni["any"] = set().union(*uni.values()) if uni else set()
    return uni


def check_refs(docs: dict) -> list:
    uni = _universe(docs)
    dangling, foreign = [], []
    for name, key, _kind in GROUPS:
        for item in _items(docs.get(name), key):
            where = f"{name}:{key}/{item.get('id')}"
            if ANSWER_TRACK_ID_RE.match(str(item.get("id") or "")):
                foreign.append(f"{where}.id")
            for field, target in REF_FIELDS.items():
                for ref in _as_list(item.get(field)):
                    if ANSWER_TRACK_ID_RE.match(ref):
                        foreign.append(f"{where}.{field}={ref}")
                    elif ref not in uni.get(target, set()):
                        dangling.append(f"{where}.{field}={ref}")
    return [
        ("store.fk_integrity", "blocking", "FAIL" if dangling else "PASS",
         f"실재하지 않는 참조 {len(dangling)}건: {'; '.join(dangling[:4])}" if dangling
         else f"참조 필드 {len(REF_FIELDS)}종 전부 실재 항목을 가리킴"),
        ("store.number_space_isolation", "blocking", "FAIL" if foreign else "PASS",
         f"id·참조 자리에 답변 트랙 번호 {len(foreign)}건: {'; '.join(foreign[:4])}" if foreign
         else "id·참조 자리에 답변 트랙 번호 유입 0건 (산문 이력 언급은 허용)"),
    ]


def check_parity(docs: dict) -> list:
    tx, rr = docs.get("taxonomy.yaml"), docs.get("rule_registry.yaml")
    if tx is None or rr is None:
        return [("store.taxonomy_registry_parity", "blocking", "SKIP",
                 "taxonomy 또는 rule_registry 부재 — 대응 검사 불가")]
    a, b = set(_ids(tx, "categories")), set(_ids(rr, "rules"))
    gap = sorted((a - b) | (b - a))
    return [("store.taxonomy_registry_parity", "blocking", "FAIL" if gap else "PASS",
             f"taxonomy↔registry 한쪽에만 있는 규칙 {len(gap)}건: {', '.join(gap)}" if gap
             else f"규칙 {len(a)}건이 taxonomy·registry 양쪽에 대응")]


def _cycle_of(pattern: dict, cycle_ids: list) -> str:
    """`discovered_in`의 접두사를 등록된 사이클 ID와 대조한다.

    긴 ID부터 비교하고, 일치하는 ID가 없으면 `미등재`로 집계한다.
    """
    text = str(pattern.get("discovered_in") or "")
    for cid in sorted(cycle_ids, key=len, reverse=True):
        if text.startswith(cid):
            return cid
    return "미등재"


def _breakdown_drift(label: str, declared, items: list, key_of) -> list:
    """선언된 내역별 건수를 항목에서 집계한 값과 양방향으로 대조한다.

    선언과 집계의 건수 차이뿐 아니라, 집계에만 있는 사이클·원인 범주도 반환한다.
    선언과 집계가 모두 0인 항목은 일치로 처리한다.
    """
    if not isinstance(declared, dict):
        return []
    real: dict = {}
    for it in items:
        k = key_of(it)
        real[k] = real.get(k, 0) + 1
    out = [f"{label}.{k}={v} ≠ 실제 {real.get(k, 0)}"
           for k, v in sorted(declared.items()) if v != real.get(k, 0)]
    out += [f"{label} 에 없는 칸 {k}={v}"
            for k, v in sorted(real.items()) if k not in declared]
    return out


def check_counters(docs: dict) -> list:
    bad = []
    for name, (list_key, counter) in COUNTERS.items():
        doc = docs.get(name)
        if doc is None or counter is None:
            continue
        actual, declared = len(_items(doc, list_key)), doc.get(counter)
        if declared != actual:
            bad.append(f"{name}.{counter}={declared} ≠ 실제 {actual}")

    st, ap = docs.get("stats.yaml") or {}, docs.get("antipatterns.yaml")
    cum = st.get("cumulative") or {}
    expect = {
        "total_cycles": len(_items(st, "cycles")),
        "total_taxonomy_categories": len(_items(docs.get("taxonomy.yaml"), "categories")),
        "total_patterns": len(_items(docs.get("patterns.yaml"), "patterns")),
        "total_fix_recipes": len(_items(docs.get("fix_recipes.yaml"), "recipes")),
        "total_antipatterns": len(_items(ap, "antipatterns")),
        "total_near_misses": len(_items(ap, "near_misses")),
        "total_gates": len([r for r in _items(docs.get("rule_registry.yaml"), "rules")
                            if str(r.get("status") or "") == "enforced"]),
    }
    bad += [f"stats.cumulative.{k}={cum[k]} ≠ 실제 {v}"
            for k, v in expect.items() if k in cum and cum[k] != v]

    # 총계가 같아도 상태·심각도·사이클별 내역이 다를 수 있으므로 모두 대조한다(FP-R21).
    pats = _items(docs.get("patterns.yaml"), "patterns")
    cm = (docs.get("patterns.yaml") or {}).get("compounding_metrics") or {}
    cycle_ids = [str(c.get("id")) for c in _items(st, "cycles") if c.get("id")]
    bad += _breakdown_drift("stats.cumulative.recipes_by_status", cum.get("recipes_by_status"),
                            _items(docs.get("fix_recipes.yaml"), "recipes"),
                            lambda r: str(r.get("status") or ""))
    bad += _breakdown_drift("patterns.compounding_metrics.patterns_by_severity",
                            cm.get("patterns_by_severity"), pats,
                            lambda p: str(p.get("severity") or ""))
    bad += _breakdown_drift("patterns.compounding_metrics.patterns_by_cycle",
                            cm.get("patterns_by_cycle"), pats,
                            lambda p: _cycle_of(p, cycle_ids))
    bad += _breakdown_drift("stats.cumulative.patterns_by_root_cause",
                            cum.get("patterns_by_root_cause"), pats,
                            lambda p: str(p.get("root_cause_category") or ""))

    if "total_patterns" in cm and cm["total_patterns"] != expect["total_patterns"]:
        bad.append(f"patterns.compounding_metrics.total_patterns={cm['total_patterns']} "
                   f"≠ 실제 {expect['total_patterns']}")
    # 한 번의 실행으로 모든 불일치를 확인할 수 있도록 전체 목록을 출력한다.
    return [("store.counters", "blocking", "FAIL" if bad else "PASS",
             f"카운터 드리프트 {len(bad)}건: {'; '.join(bad)}" if bad
             else "선언 카운터 전부 실제 항목 수와 일치")]


def check_enforcement(docs: dict) -> list:
    """게이트 파일과 러너 소스의 도구명 등록을 대조한다. 실제 실행 성공은 별도 실행으로 확인한다."""
    rr = docs.get("rule_registry.yaml")
    if rr is None:
        return [("store.doctrine_enforcement_pair", "blocking", "SKIP",
                 "rule_registry 부재 — doctrine-enforcement 짝 검사 불가")]
    rules = [r for r in _items(rr, "rules") if str(r.get("status") or "") == "enforced"]
    if not rules:
        return [("store.doctrine_enforcement_pair", "blocking", "SKIP",
                 "enforced 규칙 0건 — 검사할 짝이 없다(무검증은 통과가 아니다)")]
    bad, registrations = [], {}
    for r in rules:
        rid = str(r.get("id"))
        gate = str(r.get("gate_path") or "").strip()
        runner = str(r.get("enforcement_path") or "").strip()
        if not gate or not (PROJECT_ROOT / gate).is_file():
            bad.append(f"{rid}: gate_path 부재 ({gate or '미기재'})")
        elif not runner or not (PROJECT_ROOT / runner).is_file():
            bad.append(f"{rid}: enforcement_path 부재 ({runner or '미기재'})")
        else:
            if runner not in registrations:
                try:
                    tree = ast.parse((PROJECT_ROOT / runner).read_text(encoding="utf-8"))
                    docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                                  if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                                                       ast.ClassDef)) and node.body
                                  and isinstance(node.body[0], ast.Expr)
                                  and isinstance(node.body[0].value, ast.Constant)
                                  and isinstance(node.body[0].value.value, str)}
                    registrations[runner] = {
                        Path(node.value).name for node in ast.walk(tree)
                        if isinstance(node, ast.Constant) and isinstance(node.value, str)
                        and id(node) not in docstrings}
                except (OSError, UnicodeDecodeError, SyntaxError) as exc:
                    registrations[runner] = set()
                    bad.append(f"{rid}: 러너를 읽거나 파싱하지 못함 ({type(exc).__name__})")
                    continue
            if Path(gate).name not in registrations[runner]:
                bad.append(f"{rid}: {Path(runner).name} 소스에 {Path(gate).name} 등록이 없음")
    return [("store.doctrine_enforcement_pair", "blocking", "FAIL" if bad else "PASS",
             f"enforced 규칙 등록 확인 오류 {len(bad)}건: {'; '.join(bad[:4])}" if bad
             else f"enforced 규칙 {len(rules)}건 전부 게이트 실재 ∧ 러너 소스에 도구명 등록 (실행 성공은 별도 검증)")]


def check_cycles(docs: dict) -> list:
    st = docs.get("stats.yaml")
    if st is None:
        return [("store.cycle_records", "blocking", "SKIP", "stats 부재 — 사이클 기록 검사 불가")]
    cycles = _items(st, "cycles")
    closed_gap, open_gap = [], []
    for c in cycles:
        cid = str(c.get("id"))
        if (CYCLES / cid).is_dir():
            continue
        (closed_gap if str(c.get("status") or "") == "closed" else open_gap).append(cid)
    out = [("store.cycle_records", "blocking", "FAIL" if closed_gap else "PASS",
            f"closed 사이클인데 기록 디렉토리 부재 {len(closed_gap)}건: {', '.join(closed_gap)}"
            if closed_gap else
            f"사이클 {len(cycles)}건 — closed 전부 {_rel(CYCLES)}/ 아래 기록 보유")]
    if not cycles:
        out = [("store.cycle_records", "blocking", "SKIP", "등재된 사이클 0건")]
    if open_gap:
        out.append(("store.open_cycle_records", "advisory", "FAIL",
                    f"open 사이클 기록 디렉토리 미개설 {len(open_gap)}건: {', '.join(open_gap)} — "
                    "닫을 때까지 결함·검증 기록이 갈 곳이 없다"))
    # 기록 디렉터리에서 stats.cycles로도 대조해, 선언 목록에서 빠진 사이클을 검출한다.
    # 선언 목록만 순회하면 기록 디렉터리가 있어도 등재되지 않은 사이클은 검사할 수 없다.
    listed = {str(c.get("id")) for c in cycles}
    recorded = {d.name for d in CYCLES.iterdir() if d.is_dir()} if CYCLES.is_dir() else set()
    stray = sorted(recorded - listed)
    out.append(("store.cycle_registered", "blocking", "FAIL" if stray else "PASS",
                f"기록 디렉토리는 있는데 stats.cycles 에 등재되지 않은 사이클 {len(stray)}건: "
                f"{', '.join(stray)} — 등재 밖 회전의 결함은 회전별 내역 어디에도 서지 않는다"
                if stray else
                f"{_rel(CYCLES)}/ 아래 기록 디렉토리 {len(recorded)}건 전부 등재됨"))
    return out


def _split_citation(value: str):
    """연결된 인용을 (원문, 검사 경로, 삭제 선언 여부)로 분리한다.

    슬래시가 없는 이름·산문도 집계용으로 반환하며 검사 경로는 빈 문자열로 둔다.
    `EVIDENCE_ABSENT_MARK`가 있으면 표기를 제거하고 삭제 선언 여부를 함께 반환한다.
    """
    for part in str(value).split(EVIDENCE_SEP):
        part = part.strip()
        marked = part.startswith(EVIDENCE_ABSENT_MARK)
        if marked:
            part = part[len(EVIDENCE_ABSENT_MARK):].strip()
        m = EVIDENCE_HEAD_RE.match(part.lstrip("`"))
        tok = m.group(0).rstrip("/.,") if m else ""
        if "/" not in tok:
            # 경로 검사 대상이 아닌 인용도 집계에 포함한다.
            yield part, "", marked
            continue
        kept = []
        for seg in tok.split("/"):
            if EVIDENCE_PLACEHOLDER & set(seg):
                break
            kept.append(seg)
        yield tok, "/".join(kept), marked


def _evidence_citations(docs: dict) -> list:
    """저장소가 경로로 적어 둔 인용을 (자리, 원문, 판정할 경로, 부재 선언 여부) 로 편다."""
    out = []
    for item in _items(docs.get("patterns.yaml"), "patterns"):
        where = f"patterns.yaml:patterns/{item.get('id')}.affected_components"
        for v in _as_list(item.get("affected_components")):
            out += [(where, raw, probe, mark) for raw, probe, mark in _split_citation(v)]
    for item in _items(docs.get("fix_recipes.yaml"), "recipes"):
        layers = item.get("layers")
        if not isinstance(layers, dict):
            continue
        for lname in sorted(layers):
            layer = layers[lname]
            loc = layer.get("location") if isinstance(layer, dict) else None
            if not loc:
                continue
            where = f"fix_recipes.yaml:recipes/{item.get('id')}.layers.{lname}.location"
            out += [(where, raw, probe, mark) for raw, probe, mark in _split_citation(loc)]
    return out


def check_evidence_paths(docs: dict) -> list:
    """패턴·레시피에 기록된 경로 인용과 대상 경로의 존재 여부를 대조한다.

    경로는 저장소 루트 기준이며, 자리표·글롭이 포함된 경로는 고정된 접두 디렉토리까지
    확인한다. 대상이 없으면 EVIDENCE_ABSENT_MARK가 필요하고, 대상이 존재하면서
    부재 마커가 붙어 있어도 FAIL이다. 검사할 경로 인용이 0건이면 FAIL이다."""
    name = "store.evidence_paths"
    cites = _evidence_citations(docs)
    judged = [c for c in cites if c[2]]
    if not judged:
        # 경로 형식으로 해석할 수 있는 인용이 없으면 판정 대상 0건으로 FAIL을 보고한다.
        return [(name, "blocking", "FAIL",
                 "경로 모양의 인용 0건 — 판정 대상이 없는 것은 통과가 아니다")]
    orphan, stale_mark = [], []
    for where, raw, probe, marked in judged:
        exists = (PROJECT_ROOT / probe).exists()
        if not exists and not marked:
            orphan.append(f"{where} → {raw}")
        elif exists and marked:
            stale_mark.append(f"{where} → {raw}")
    bad = ([f"고아 인용 {len(orphan)}건: {'; '.join(orphan[:3])}"] if orphan else []) + \
          ([f"{EVIDENCE_ABSENT_MARK} 로 적혔으나 자리가 살아 있는 인용 {len(stale_mark)}건: "
            f"{'; '.join(stale_mark[:3])}"] if stale_mark else [])
    if bad:
        return [(name, "blocking", "FAIL", " / ".join(bad))]
    declared = sum(1 for c in judged if c[3])
    return [(name, "blocking", "PASS",
             f"경로 인용 {len(judged)}건 전부 자리와 정합 — 실재 {len(judged) - declared}건 · "
             f"{EVIDENCE_ABSENT_MARK} 선언 {declared}건 "
             f"(경로 주장이 아닌 인용 {len(cites) - len(judged)}건은 판정 대상 밖)")]


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

def adjudicated(rows: list) -> int:
    return sum(1 for check, tier, status, _ in rows
               if tier == "blocking" and status in ("PASS", "FAIL")
               and str(check).split(".", 1)[0] != PRECONDITION_FAMILY)



def _documented_rows() -> tuple:
    """프로세스 문서의 지정 표에서 검사 이름 집합을 추출한다.

    표 첫 칸의 백틱 안에 있는 이름만 센다. 다른 칸이나 산문에 적힌 파일명·payload
    필드를 검사 이름으로 집계하지 않도록 추출 위치를 제한한다.
    """
    if not PROCESS_DOC.is_file():
        return (None, "프로세스 문서 부재")
    lines = PROCESS_DOC.read_text(encoding="utf-8").splitlines()
    start = next((i for i, l in enumerate(lines)
                  if l.startswith("###") and ROW_TABLE_SECTION in l), None)
    if start is None:
        return (None, f"판정 행 절('{ROW_TABLE_SECTION}')을 찾지 못함")
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith("## ")), len(lines))
    out = set()
    for l in lines[start:end]:
        s = l.strip()
        if not s.startswith("|") or set(s) <= set("|- :"):
            continue
        out.update(re.findall(r"`([a-z_0-9]+\.[a-z_0-9]+)`", s.split("|")[1]))
    return (out, f"{ROW_TABLE_SECTION} 절 {end - start}행")


def check_gate_rows_documented() -> list:
    """게이트 소스에서 추출한 판정 이름과 문서의 검사 목록을 양방향으로 대조한다.

    코드에만 있는 blocking 판정은 문서 누락으로, 문서에만 있고 코드의 blocking·advisory
    어느 쪽에도 없는 이름은 오래된 기록으로 보고한다. 게이트 소스의 계수와 수동 작성한
    문서 표를 독립적으로 읽어, 한쪽 변경이 다른 쪽에 반영됐는지 확인한다(FP-R25).
    """
    name = "contract.gate_rows_documented"
    try:
        census = count_gate_rows.census()
    except Exception as e:  # noqa: BLE001 - 소스 계수 실패 시 문서 목록과 대조할 수 없음
        return [(name, "blocking", "SKIP", f"게이트 계수를 세우지 못함: {e}")]
    stuck = sorted({r for d in census.values() for r in d.get("unresolved") or []})
    missed = sorted({r for d in census.values() for r in d.get("missed") or []})
    if stuck or missed:
        return [(name, "blocking", "FAIL",
                 f"게이트 소스에서 풀리지 않은 이름 {len(stuck)}건 · 어느 판정에도 매이지 않은 "
                 f"행꼴 리터럴 {len(missed)}건 — 세지 못한 행은 문서에 없어도 드러나지 않는다")]
    blocking = {r for d in census.values() for r in d["blocking"]}
    advisory = {r for d in census.values() for r in d["advisory"]}
    documented, where = _documented_rows()
    if documented is None:
        return [(name, "blocking", "FAIL", f"{where} — 대조 대상이 없으면 통과가 아니다")]
    if not blocking:
        return [(name, "blocking", "SKIP", "게이트가 내는 blocking 판정 행 0건")]
    undoc = sorted(blocking - documented)
    stale = sorted(documented - blocking - advisory)
    if undoc or stale:
        parts = []
        if undoc:
            parts.append(f"문서에 없는 판정 행 {len(undoc)}건: {', '.join(undoc[:6])}")
        if stale:
            parts.append(f"게이트가 내지 않는 행 {len(stale)}건: {', '.join(stale[:6])}")
        return [(name, "blocking", "FAIL", " · ".join(parts))]
    return [(name, "blocking", "PASS",
             f"blocking 판정 행 {len(blocking)}종 전부 {where} 에 기재 · "
             f"문서에만 남은 행 0건")]


def _falsification_sources() -> str:
    """같은 디렉터리의 test_*.py 소스를 연결해 판정 이름 검색에 사용한다.

    정규식 안의 판정 이름도 찾도록 역슬래시를 제거한다. 이름이 소스에 등장하는지만
    확인하며 테스트 실행 여부나 성공 여부를 판정하지 않는다.
    """
    d = Path(__file__).resolve().parent
    return "\n".join(f.read_text(encoding="utf-8") for f in sorted(d.glob("test_*.py"))).replace("\\", "")


def check_declared_figures(docs: dict) -> list:
    """저장소가 적어 둔 게이트 행 계수가 실측과 같은가.

    이 수들은 회전마다 움직이고(67 → 72 → 74 → 75 → 95 → …) 저장소 여러 자리에 손으로
    옮겨 적힌다. 옮겨 적은 값을 붙드는 것이 없으면 한 자리를 고치고 나머지를 두는 부분 수리가
    남고, 그 상태의 저장소는 같은 사건에 두 개의 수를 적은 채 녹색이다(FP-R22). 실제로
    fp-cycle-02 에서 하네스 확인 건수가 두 자리는 갱신되고 두 자리는 낡은 채 지나갔다.

    닫는 방식은 대조가 아니라 **자리 줄이기**다. 실측으로 도출되는 수는 선언 카운터 한
    자리에만 두고 그 자리를 기계가 붙든다. 산문이 같은 수를 다시 적으면 그 사본은 여전히
    검사 밖이며, 그 한계는 known_gaps 에 적는다.

    선언이 없으면 통과가 아니다 — 대조 대상이 사라지는 것으로 이 검사를 끌 수 없어야 한다.
    선언에 없는 항목(게이트가 도출할 수 있는데 저장소가 적지 않은 수)도 낸다. 반대로 게이트가
    도출하지 못하는 이름을 선언하면 그 칸은 아무도 보지 않으므로 그것도 낸다.
    """
    name = "contract.figures_current"
    cum = (docs.get("stats.yaml") or {}).get("cumulative") or {}
    declared = cum.get(FIGURES_KEY)
    if not isinstance(declared, dict) or not declared:
        return [(name, "blocking", "FAIL",
                 f"stats.cumulative.{FIGURES_KEY} 선언 부재 — 대조 대상이 없으면 통과가 아니다")]
    try:
        census = count_gate_rows.census()
    except Exception as e:  # noqa: BLE001 - 계수가 서지 않으면 판정 불가
        return [(name, "blocking", "SKIP", f"게이트 계수를 세우지 못함: {e}")]
    blocking = {r for d in census.values() for r in d["blocking"]}
    advisory_only = {r for d in census.values() for r in d["advisory"]} - blocking
    src = _falsification_sources()
    actual = {
        "blocking": len(blocking),
        "advisory_only": len(advisory_only),
        "named_in_falsification_source": len({r for r in blocking if r in src}),
    }
    bad = [f"{FIGURES_KEY}.{k}={declared[k]} ≠ 실측 {v}"
           for k, v in sorted(actual.items()) if k in declared and declared[k] != v]
    bad += [f"{FIGURES_KEY} 에 없는 항목 {k}={v}"
            for k, v in sorted(actual.items()) if k not in declared]
    bad += [f"{FIGURES_KEY}.{k} 는 게이트가 도출하지 못하는 수 — 선언해도 대조되지 않는다"
            for k in sorted(set(declared) - set(actual))]
    if bad:
        return [(name, "blocking", "FAIL", f"계수 드리프트 {len(bad)}건: {'; '.join(bad)}")]
    return [(name, "blocking", "PASS",
             f"선언 계수 {len(actual)}종 전부 실측과 일치 — blocking {actual['blocking']}종 · "
             f"advisory 전용 {actual['advisory_only']}종 · 하네스 소스에 이름이 서는 행 "
             f"{actual['named_in_falsification_source']}종")]


SCRIPT_DIR = Path(__file__).resolve().parent
_VERSION_DECL = re.compile(r'^__version__ = "([0-9]+(?:\.[0-9]+)*)"', re.M)
_CHANGELOG_ENTRY = re.compile(r"^- ([0-9]+(?:\.[0-9]+)*):", re.M)


def _ver(s: str) -> tuple:
    return tuple(int(x) for x in s.split("."))


def _module_docstring(src: str) -> str:
    """이력 항목을 읽을 모듈 docstring을 추출한다.

    소스 전체를 훑으면 산문이나 주석에 스친 `- 1.0.0:` 꼴이 이력 항목으로 읽힌다.
    """
    try:
        return ast.get_docstring(ast.parse(src)) or ""
    except SyntaxError:
        return ""


def check_gate_versions() -> list:
    """각 모듈의 __version__과 모듈 docstring에 적힌 최신 변경 이력을 대조한다.

    과거에는 이력을 쓴 뒤 버전 선언을 갱신하지 않은 사례(`layer_coverage` 1.6.0 ·
    `span_provenance` 1.12.0)와, 버전 선언 뒤 해당 이력을 적지 않은 사례
    (`flywheel_store` 1.3.0 · `test_span_provenance_gate` 1.6.0)가 관측됐다(FP-R22).
    버전 선언이 있는 모듈을 하나도 찾지 못하면 FAIL로 처리한다.

    두 값의 일치만 검사하므로, 둘 다 유지한 채 코드만 바꾼 변경은 검출하지 못한다.
    판정 이름과 문서 목록의 대응은 별도 contract.gate_rows_documented가 검사한다.
    """
    name = "contract.gate_version_current"
    seen, bad = [], []
    for f in sorted(SCRIPT_DIR.glob("*.py")):
        src = f.read_text(encoding="utf-8")
        m = _VERSION_DECL.search(src)
        if not m:
            continue
        seen.append(f.name)
        entries = _CHANGELOG_ENTRY.findall(_module_docstring(src))
        if not entries:
            bad.append(f"{f.name}: 선언 {m.group(1)} · 이력 항목 0건")
            continue
        top = max(entries, key=_ver)
        if top != m.group(1):
            way = "이력이 앞섬" if _ver(top) > _ver(m.group(1)) else "선언이 앞섬"
            bad.append(f"{f.name}: 선언 {m.group(1)} ≠ 이력 최신 {top}({way})")
    if not seen:
        return [(name, "blocking", "FAIL",
                 f"{_rel(SCRIPT_DIR)} 에서 버전을 선언한 모듈을 하나도 찾지 못했다 — "
                 "대조 대상이 없으면 통과가 아니다")]
    if bad:
        return [(name, "blocking", "FAIL",
                 f"버전 드리프트 {len(bad)}건: {'; '.join(bad)}")]
    return [(name, "blocking", "PASS",
             f"버전을 선언한 모듈 {len(seen)}종 전부 이력 최신 항목과 선언이 일치")]


def report(rows: list) -> int:
    for check, tier, status, detail in rows:
        print(f"[{status}] {tier:<8s} store/{check} — {detail}")
    bf = sum(1 for _, t, s, _ in rows if t == "blocking" and s == "FAIL")
    af = sum(1 for _, t, s, _ in rows if t == "advisory" and s == "FAIL")
    print(f"\n[요약] 저장소 1벌 / 검사 {len(rows)}건 — "
          f"PASS {sum(1 for _, _, s, _ in rows if s == 'PASS')}, FAIL {bf + af} "
          f"(blocking {bf} / advisory {af}), SKIP {sum(1 for _, _, s, _ in rows if s == 'SKIP')}")
    if bf:
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL {bf}건, exit 1")
    return 1 if bf else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="feature-planning flywheel 저장소 정합 게이트")
    ap.add_argument("--case-dir", help="호출 호환용 — 이 게이트는 케이스가 아니라 저장소를 본다")
    ap.parse_args()

    print(f"=== check_feature_flywheel_store v{__version__} ===")
    print(f"저장소: {_rel(LESSONS)}")

    docs, missing = load_store()
    rows = [("artifact.store_files", "blocking", "FAIL" if missing else "PASS",
             f"저장소 파일 결손·파손 {len(missing)}건: {', '.join(missing)}" if missing
             else f"저장소 {len(STORE_FILES)}종 실재·파싱 정상")]
    if missing:
        rows.append(("store.nothing_adjudicated", "blocking", "FAIL",
                     "저장소를 읽지 못해 내부 정합을 판정하지 못했다 — 무검증은 통과가 아니다"))
        return report(rows)

    rows += check_ids(docs) + check_refs(docs) + check_parity(docs)
    rows += check_counters(docs) + check_enforcement(docs) + check_cycles(docs)
    rows += check_evidence_paths(docs)
    rows += check_gate_rows_documented() + check_declared_figures(docs)
    rows += check_gate_versions()
    if not adjudicated(rows):
        rows.append(("store.nothing_adjudicated", "blocking", "FAIL",
                     "blocking 검사가 전부 SKIP — 무검증은 통과가 아니다"))
    return report(rows)


if __name__ == "__main__":
    raise SystemExit(main())
