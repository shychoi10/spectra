"""Tier 1~4 후보 CQ의 생성 규칙과 기존 파일을 대조하고 결과를 저장한다.

생성기는 코드의 선언으로 logs 아래 cq_test_dataset.dq_*candidates.json을 만든다.
재생성 전에 문항 ID·쿼리·평가 방식·설명 문구를 기존 파일과 양방향으로 비교한다.

  - gate_changed: cypher 또는 evaluation이 달라 판정 기준이 변경된다.
  - disk_only: 기존 파일에만 있는 문항으로, 재생성하면 삭제된다.
  - missing: 생성 규칙에만 있는 문항으로, 재생성하면 추가된다.
  - prose_drift: 판정 기준은 같고 category 또는 question 문구만 다르다.

gate_changed와 disk_only는 근거를 검토한 뒤 --rebaseline으로 실행해야 저장한다.
관측값에 맞춰 기준값을 자동 변경하지 않으며, 사람이 남긴 측정 근거도 보존한다.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from scripts.common.common.atomic_io import write_text_atomic

# 판정 집합을 바꾸는 drift. 이 종류가 있으면 `--rebaseline` 없이 쓰지 않는다.
BLOCKING_KINDS = frozenset({"gate_changed", "disk_only"})

# 생성 규칙이 관리하는 필드. 기존 파일과 다르면 변경 항목으로 보고한다.
GENERATED_QUESTION_KEYS = ("category", "question", "cypher", "evaluation")
GATE_QUESTION_KEYS = ("cypher", "evaluation")

# 생성 규칙에 근거가 있으면 그 값을 사용하고, 없으면 기존 파일의 근거를 보존한다.
# baseline_date는 후보 파일의 최초 생성일이다. WG·지표별 기준값 변경일은
# docs/common/baselines/의 기록에서 관리한다.
PRESERVED_METADATA_KEYS = ("baseline_date", "note", "baseline_note")
PRESERVED_QUESTION_KEYS = ("baseline_note",)

Grouped = dict[tuple[str, int], list[dict]]
PathFor = Callable[[str, int], Path]


def question_index(questions: list[dict], source: str) -> dict[str, dict]:
    """문항을 ID로 색인하고 빈 ID나 중복 ID를 거절한다."""
    if not isinstance(questions, list):
        raise ValueError(f"{source}: questions must be an array")
    indexed = {}
    for question in questions:
        if not isinstance(question, dict):
            raise ValueError(f"{source}: each question must be an object")
        identity = question.get("id")
        if not isinstance(identity, str) or not identity.strip():
            raise ValueError(f"{source}: question ID must be a nonempty string")
        if identity in indexed:
            raise ValueError(f"{source}: duplicate question ID {identity!r}")
        indexed[identity] = question
    return indexed


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    """동일한 JSON 객체 키가 둘 이상 선언되면 오류를 발생시킨다."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key {key!r}")
        result[key] = value
    return result


def load_existing(path: Path) -> dict | None:
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(payload, dict) or not isinstance(payload.get("metadata"), dict):
        raise ValueError(f"{path}: candidate file requires metadata and questions")
    question_index(payload.get("questions"), str(path))
    return payload


def same_generated_field(old: dict, fresh: dict, field: str) -> bool:
    """생성 필드를 비교하며 evaluation은 필드 유무와 JSON 자료형도 대조한다."""
    if field == "evaluation":
        if (field in old) != (field in fresh):
            return False
        # Python equality treats True and 1 as equal; the evaluator schema does not.
        return json.dumps(old.get(field), sort_keys=True, allow_nan=False) == json.dumps(
            fresh.get(field), sort_keys=True, allow_nan=False)
    return old.get(field) == fresh.get(field)


def parse_flags(argv: list[str], usage: str) -> tuple[bool, bool] | None:
    """(verify_only, rebaseline). 모르는 인자가 있으면 사용법을 찍고 None."""
    args = list(argv)
    verify_only = "--verify-only" in args
    rebaseline = "--rebaseline" in args
    for flag in ("--verify-only", "--rebaseline"):
        while flag in args:
            args.remove(flag)
    if args:
        print(f"알 수 없는 인자: {args}\n\n{usage}")
        return None
    return verify_only, rebaseline


def compare(grouped: Grouped, path_for: PathFor, label: str) -> list[dict]:
    """생성할 CQ와 기존 파일을 WG·Phase별로 대조해 변경 항목을 반환한다."""
    problems: list[dict] = []

    print(f"\n=== EMITTED GATE 대조 (디스크 {label}) ===")
    for (wg, phase), questions in grouped.items():
        fresh_index = question_index(questions, f"literal {wg} phase-{phase}")
        existing = load_existing(path_for(wg, phase))
        if existing is None:
            print(f"{wg:<6} phase-{phase}  (파일 없음 — 신규 생성 대상)")
            problems.append({"wg": wg, "phase": phase, "cq": "(file)",
                             "kind": "missing", "field": None, "disk": None, "fresh": None})
            continue
        prior = question_index(existing["questions"], str(path_for(wg, phase)))
        for cq in sorted(prior.keys() - fresh_index.keys()):
            problems.append({"wg": wg, "phase": phase, "cq": cq, "kind": "disk_only",
                             "field": None, "disk": None, "fresh": None})
        for fresh in questions:
            old = prior.get(fresh["id"])
            if old is None:
                problems.append({"wg": wg, "phase": phase, "cq": fresh["id"], "kind": "missing",
                                 "field": None, "disk": None, "fresh": None})
                continue
            for field in GENERATED_QUESTION_KEYS:
                if not same_generated_field(old, fresh, field):
                    problems.append({
                        "wg": wg, "phase": phase, "cq": fresh["id"],
                        "kind": "gate_changed" if field in GATE_QUESTION_KEYS else "prose_drift",
                        "field": field, "disk": old.get(field), "fresh": fresh.get(field),
                    })

    if not problems:
        print("모든 WG × phase 의 CQ 가 리터럴과 일치 ✅")
    else:
        for p in problems:
            print(f"{p['wg']:<6} phase-{p['phase']}  {p['cq']:<24} {p['kind']}"
                  + (f" [{p['field']}]" if p["field"] else ""))
    return problems


def report(problems: list[dict], rebaseline: bool, literal_name: str, note_place: str) -> None:
    by_kind = {k: [p for p in problems if p["kind"] == k]
               for k in ("gate_changed", "disk_only", "prose_drift", "missing")}

    if by_kind["gate_changed"]:
        print(f"\n=== 🔴 gate 변경 {len(by_kind['gate_changed'])}건 (cypher · evaluation 판정 기준이 달라짐) ===")
        for p in by_kind["gate_changed"]:
            print(f"  [{p['wg']} phase-{p['phase']}] {p['cq']}")
            print(f"    디스크: {p['disk']}")
            print(f"    리터럴: {p['fresh']}")
    if by_kind["disk_only"]:
        print(f"\n=== 🔴 리터럴에 없는 디스크 CQ {len(by_kind['disk_only'])}건 (다시 쓰면 이 CQ 가 사라짐) ===")
        for p in by_kind["disk_only"]:
            print(f"  [{p['wg']} phase-{p['phase']}] {p['cq']}")
    if by_kind["prose_drift"]:
        print(f"\n=== 산문 drift {len(by_kind['prose_drift'])}건 (gate 는 같고 문구만 다름) ===")
        for p in by_kind["prose_drift"]:
            print(f"  [{p['wg']} phase-{p['phase']}] {p['cq']} [{p['field']}]")
            print(f"    디스크: {p['disk']}")
            print(f"    리터럴: {p['fresh']}")
    if by_kind["missing"]:
        print(f"\n=== 디스크에 없는 CQ {len(by_kind['missing'])}건 ===")
        for p in by_kind["missing"]:
            print(f"  [{p['wg']} phase-{p['phase']}] {p['cq']}")

    if any(by_kind[k] for k in BLOCKING_KINDS) and not rebaseline:
        print("\n🔴 ABORT — 파일을 하나도 쓰지 않았습니다.")
        print(f"   {literal_name} 리터럴이 디스크 CQ 의 gate 와 다르거나, 디스크에만 있는 CQ 가")
        print("   있습니다. 어느 쪽이 검토 근거를 갖춘 정본인지는 코드가 자동 선택하지 않습니다.")
        print("\n다음 단계: 공통 운영 규칙에 따라 변경 근거와 영향을 검토한 뒤 정상·반례·회귀 검사로 확인합니다.")
        print(f"  1. 디스크가 정본이면 → {literal_name} 리터럴을 디스크에 맞춘다")
        print("     (디스크에만 있는 CQ 는 리터럴에 다시 넣는다)")
        print(f"  2. 리터럴이 정본(의도적 재-pin)이면 → 근거를 {note_place} 에 남기고")
        print("     `--rebaseline` 로 재실행한다")
        print("  🔴 실측치로 자동 동기화 금지 — baseline 의 회귀 감지 능력이 사라집니다.")


def write(grouped: Grouped, path_for: PathFor,
          make_metadata: Callable[[str, int], dict]) -> None:
    """모든 입력을 직렬화한 뒤 파일별로 교체하고 사람의 근거를 보존한다."""
    prepared = []
    for (wg, phase), questions in grouped.items():
        out_path = path_for(wg, phase)
        existing = load_existing(out_path) or {}
        prior = question_index(existing.get("questions", []), str(out_path))
        merged_questions = []
        for fresh in questions:
            q = dict(fresh)
            old = prior.get(q["id"]) or {}
            for key in PRESERVED_QUESTION_KEYS:
                if key in old and key not in q:
                    q[key] = old[key]
            merged_questions.append(q)
        meta = dict(make_metadata(wg, phase))
        for key in PRESERVED_METADATA_KEYS:
            if key in existing.get("metadata", {}):
                meta[key] = existing["metadata"][key]
        payload = {"metadata": meta, "questions": merged_questions}
        if out_path.is_symlink():
            raise ValueError(f"candidate output must not be a symlink: {out_path}")
        prepared.append((out_path, json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), len(questions)))
    for out_path, text, count in prepared:
        write_text_atomic(out_path, text)
        print(f"WROTE {out_path} ({count} CQ)")
    print(f"\n총 {sum(len(v) for v in grouped.values())} CQ in {len(grouped)} 파일")


def run(grouped: Grouped, path_for: PathFor, make_metadata: Callable[[str, int], dict], *,
        verify_only: bool, rebaseline: bool, label: str, literal_name: str,
        note_place: str) -> int:
    """변경 항목을 대조하고 검증 모드와 기준값 변경 허용 여부에 따라 저장한다."""
    try:
        problems = compare(grouped, path_for, label)
    except (OSError, ValueError) as exc:
        print(f"\n🔴 ABORT — 후보 CQ 입력을 확인하세요: {exc}")
        return 1
    if problems:
        report(problems, rebaseline, literal_name, note_place)
        if any(p["kind"] in BLOCKING_KINDS for p in problems) and not rebaseline:
            return 1
        if verify_only:
            print("\n🔴 --verify-only: 위 drift 가 남아 있습니다 (재생성으로 해소).")
            return 1

    if verify_only:
        print(f"\n✅ --verify-only: {literal_name} 리터럴 ↔ 디스크 {label} 정합")
        return 0

    try:
        write(grouped, path_for, make_metadata)
    except (OSError, TypeError, ValueError) as exc:
        print(f"\n🔴 CQ 출력 오류: {exc}")
        return 1
    return 0
