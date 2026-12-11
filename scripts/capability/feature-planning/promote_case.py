#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""입력 synthesis.json에 승격 델타를 적용해 출력 디렉터리에 저장한다.

닫힌 케이스의 본문을 직접 수정하지 않고 합성 입력의 변경을 델타 파일로 기록한다.
이 도구는 synthesis.json만 쓰며, 본문·범위·원장·회수 기록은 후속 합성으로 생성한다.

lane_reorder는 이전 단계 번호를 새 순서로 지정한다. 단계 순서를 바꿀 때
completion[].anchor.steps에도 같은 번호 변환을 적용한다. lane_preconditions,
axis_actions_add, row_actors, bounds_novelty, axis_open_items, glossary_meanings,
axis_completion_observations, lane_step_texts, axis_bounds_deduplicate,
axis_bounds_corrections, axis_premises, open_decision_corrections,
open_decisions 변경도 지원한다. glossary_meanings는 기존 용어의 뜻만 교체한다.
axis_completion_observations는 {축: {expected_count: 행 수, rows: [
{row: 1부터 시작하는 행 번호, expected: 기존 행 전체, observation: 새 관측 문구}]}}이다.
전체 행 수와 기존 행이 정확히 맞을 때 관측 문구만 교체하며 근거·주체·참조는 유지한다.
lane_step_texts도 같은 형식이며 축 대신 lane id, observation 대신 text를 사용한다.
lane_artifact_mentions도 전체 단계·개수를 대조하며 artifact_mentions만 교체한다.
각 항목은 {kind, name, role, verbatim}이고 role은 background 또는 not_used이다.
유일한 원문 구간에 든 이름의 해당 발생만 사용 후보에서 제외하며 원문·근거는 유지한다.
lane_step_participants는 같은 전체 단계·개수 계약으로 선언된 actor·peer만 정정한다.
axis_bounds_deduplicate는 {축: 기존 bounds 전체 배열}로 모든 필드가 같은 중복만 제거한다.
axis_bounds_corrections는 {축: {expected_count, rows: [{row, expected, changes}]}}로
기존 전체 행을 대조하고 changes의 unit·novelty만 정정한다. 수치·근거·주체는 유지한다.
axis_premises는 {축: {expected: 기존 premise 배열, replacement: 새 배열}}로
검토한 전제 문구를 같은 개수로 교체한다. 모든 정정을 검증한 뒤 적용한다.
open_decision_corrections는 {expected: 기존 open_decisions 전체, replacement: 새 배열}로
동일 개수·담당을 유지하면서 question·why_kind·evidence만 정정한다.
NOTE의 권고와 shall 의무를 구분하는 등 원문에 근거한 정정에 사용한다.
순열·참조 단계·행 대응 검사가 실패하면 출력 파일을 저장하지 않는다.

기본은 다른 case-id의 새 디렉터리로 승격한다. 동결되지 않은 현행 입력은
--in-place --expected-sha256으로 같은 case-id에 델타를 적용할 수 있다.
읽은 입력이 바뀌었거나 SHA가 다르면 쓰지 않으며, 생성 본문은 수정하지 않는다.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import fcntl
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from synthesize import normative_actors  # noqa: E402
import plan_doc  # noqa: E402
from planning_common import validate_case_id  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402


PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())


def _lanes(doc: dict) -> dict:
    return {str(l.get("id")): l for l in (doc.get("procedure_lanes") or [])}


def _check_reorder(lane: dict, order: list) -> dict:
    """이전 번호에서 새 번호로의 대응을 반환한다. 전체 단계의 순열이 아니면 예외를 발생시킨다."""
    n = len(lane.get("steps") or [])
    if (not isinstance(order, list) or any(
            type(x) is not int and not (isinstance(x, str) and x.isdecimal()) for x in order)):
        raise SystemExit("절차 순서는 정수 단계 번호 배열이어야 합니다")
    if sorted(int(x) for x in order) != list(range(1, n + 1)):
        raise SystemExit(f"절차 `{lane.get('id')}`의 순서는 1..{n}의 모든 번호를 한 번씩 포함해야 합니다: {order}")
    return {int(old): new for new, old in enumerate(order, 1)}


def _apply_reorder(doc: dict, reorder: dict) -> dict:
    """단계 순서를 바꾸고 완료 판정의 anchor.steps에도 같은 번호 변환을 적용한다."""
    lanes = _lanes(doc)
    maps = {}
    for lid, order in reorder.items():
        lane = lanes.get(lid)
        if lane is None:
            raise SystemExit(f"순서를 변경할 절차 `{lid}`가 synthesis.json의 procedure_lanes에 없습니다")
        m = _check_reorder(lane, order)
        steps = lane["steps"]
        lane["steps"] = [steps[int(old) - 1] for old in order]
        for step in lane["steps"]:
            pre = step.get("precondition")
            if isinstance(pre, dict) and "satisfied_by" in pre:
                pre["satisfied_by"] = sorted(m[int(x)] for x in pre["satisfied_by"])
        maps[lid] = m
    moved = 0
    for ax in (doc.get("axes") or {}).values():
        for c in (ax.get("completion") or []):
            a = c.get("anchor")
            if not isinstance(a, dict):
                continue
            m = maps.get(str(a.get("lane") or ""))
            if not m:
                continue
            old = [int(x) for x in (a.get("steps") or [])]
            new = sorted(m[x] for x in old)
            if new != old:
                moved += 1
            a["steps"] = new
    return {"lanes": len(maps), "anchors_moved": moved}


def _apply_preconditions(doc: dict, pres: dict) -> int:
    lanes = _lanes(doc)
    n = 0
    for lid, per in pres.items():
        lane = lanes.get(lid)
        if lane is None:
            raise SystemExit(f"선행 조건을 변경할 절차 `{lid}`가 synthesis.json의 procedure_lanes에 없습니다")
        steps = lane.get("steps") or []
        for k, pre in per.items():
            i = int(k)
            if not 1 <= i <= len(steps):
                raise SystemExit(f"절차 `{lid}`에 {i}번 단계가 없습니다 (단계 {len(steps)}개)")
            sat = [int(x) for x in (pre.get("satisfied_by") or [])]
            if any(not 1 <= s <= len(steps) for s in sat):
                raise SystemExit(f"절차 `{lid}`의 {i}번 선행 조건이 존재하지 않는 단계를 참조합니다: {sat}")
            steps[i - 1]["precondition"] = {"text": str(pre["text"]), "satisfied_by": sat}
            n += 1
    return n


def _apply_actions(doc: dict, add: dict) -> int:
    n = 0
    for aid, rows in add.items():
        ax = (doc.get("axes") or {}).get(aid)
        if ax is None:
            raise SystemExit(f"행위 항목을 추가할 축 `{aid}`가 synthesis.json의 axes에 없습니다")
        ax.setdefault("actions", []).extend(rows)
        n += len(rows)
    return n


def _apply_row_actors(doc: dict, per_axis: dict) -> int:
    """제약값·완료 판정 행에 순서대로 주체 태그를 적용한다.

    행 수와 태그 수가 다르면 예외를 발생시킨다. 주체 태그는 후속 담당 배정에 사용한다."""
    actors = normative_actors()
    n = 0
    for aid, per_key in per_axis.items():
        ax = (doc.get("axes") or {}).get(aid)
        if ax is None:
            raise SystemExit(f"주체 태그를 추가할 축 `{aid}`가 synthesis.json의 axes에 없습니다")
        for key, tags in per_key.items():
            if key not in ("bounds", "completion"):
                raise SystemExit(f"주체 태그 대상 `{key}` 는 bounds · completion 둘 뿐이다")
            rows = ax.get(key) or []
            if len(rows) != len(tags):
                raise SystemExit(f"`{aid}.{key}` 행 {len(rows)}건에 태그 {len(tags)}건 — "
                                 "행과 태그를 같은 순서로 대응하므로 개수가 같아야 합니다")
            for row, surface in zip(rows, tags):
                dec = actors.get(str(surface))
                if dec is None:
                    raise SystemExit(f"`{aid}.{key}`의 주체 `{surface}`가 주체 선언에 없습니다")
                allowed = [str(x) for x in (dec.get("axes") or [])]
                if "*" not in allowed and aid not in allowed:
                    raise SystemExit(f"주체 `{surface}`에 축 `{aid}`가 허용되지 않습니다. "
                                     f"선언된 축 {allowed}")
                row["actor"] = str(surface)
                n += 1
    return n


def _apply_bounds_novelty(doc: dict, per_axis: dict) -> int:
    """제약값 행에 신규성 도출 값을 적용한다. 대응 행을 하나로 정하지 못하면 예외를 발생시킨다."""
    n = 0
    for aid, items in per_axis.items():
        ax = (doc.get("axes") or {}).get(aid)
        if ax is None:
            raise SystemExit(f"신규성 값을 추가할 축 `{aid}`가 synthesis.json의 axes에 없습니다")
        rows = ax.get("bounds") or []
        for it in items:
            pre = str(it["item_prefix"])
            hit = [r for r in rows if str(r.get("item") or "").startswith(pre)]
            if len(hit) != 1:
                raise SystemExit(f"`{aid}` 에서 `{pre}` 로 시작하는 제약값 행이 {len(hit)}건 — "
                                 "신규성 값을 적용하려면 정확히 한 행이 일치해야 합니다")
            hit[0]["novelty"] = it["novelty"]
            n += 1
    return n


def _apply_open_items(doc: dict, per_axis: dict) -> int:
    """검토한 미확인 항목을 축별로 교체한다. 회수 근거·판정은 바꾸지 않는다."""
    if not isinstance(per_axis, dict):
        raise SystemExit("axis_open_items는 축 id를 키로 하는 객체여야 합니다")
    for aid, items in per_axis.items():
        if aid not in (doc.get("axes") or {}):
            raise SystemExit(f"미확인 항목을 변경할 축 `{aid}`가 없습니다")
        if not isinstance(items, list) or any(not isinstance(x, str) or not x.strip() for x in items):
            raise SystemExit(f"축 `{aid}`의 open_items는 비어 있지 않은 문자열의 배열이어야 합니다")
        doc["axes"][aid]["open_items"] = items
    return len(per_axis)


def _apply_glossary_meanings(doc: dict, meanings: dict) -> int:
    """정확히 하나인 기존 용어의 정의만 교체한다. 출처와 다른 필드는 유지한다."""
    if not isinstance(meanings, dict):
        raise SystemExit("glossary_meanings는 기존 용어를 키로 하는 객체여야 합니다")
    replacements = []
    for term, meaning in meanings.items():
        if not isinstance(term, str) or not term.strip():
            raise SystemExit("용어 키는 비어 있지 않은 문자열이어야 합니다")
        if not isinstance(meaning, str) or not meaning.strip():
            raise SystemExit(f"용어 `{term}`의 뜻은 비어 있지 않은 문자열이어야 합니다")
        matches = [row for row in (doc.get("appendix_terms") or [])
                   if isinstance(row, dict) and row.get("term") == term]
        if len(matches) != 1:
            raise SystemExit(f"용어 `{term}`가 {len(matches)}개입니다. 기존 용어가 정확히 하나여야 합니다")
        replacements.append((matches[0], meaning))
    for row, meaning in replacements:
        row["meaning"] = meaning
    return len(replacements)


def _checked_text_replacements(rows: list, change: dict, label: str, field: str) -> list:
    if (not isinstance(change, dict) or set(change) != {"expected_count", "rows"}
            or type(change["expected_count"]) is not int
            or not isinstance(rows, list) or len(rows) != change["expected_count"]
            or not isinstance(change["rows"], list) or not change["rows"]):
        raise SystemExit(f"`{label}`의 행 수와 정정 계약이 맞지 않습니다")
    replacements = []
    seen = set()
    for edit in change["rows"]:
        if not isinstance(edit, dict) or set(edit) != {"row", "expected", field}:
            raise SystemExit(f"정정은 row, expected, {field}만 허용합니다")
        number = edit["row"]
        text = edit[field]
        if (type(number) is not int or not 1 <= number <= len(rows)
                or number in seen or not isinstance(edit["expected"], dict)
                or rows[number - 1] != edit["expected"]
                or not isinstance(rows[number - 1].get(field), str)
                or not isinstance(text, str) or not text.strip()):
            raise SystemExit(f"`{label}`의 정정 행 식별·기존 값·문구가 맞지 않습니다")
        seen.add(number)
        replacements.append((rows[number - 1], field, text))
    return replacements


def _apply_completion_observations(doc: dict, per_axis: dict) -> int:
    """기존 행 전체와 행 수를 대조한 뒤 관측 문구만 교체한다."""
    if not isinstance(per_axis, dict):
        raise SystemExit("axis_completion_observations는 축 id를 키로 하는 객체여야 합니다")
    replacements = []
    for aid, change in per_axis.items():
        axis = (doc.get("axes") or {}).get(aid)
        if not isinstance(axis, dict):
            raise SystemExit(f"완료 관측을 정정할 축 `{aid}`가 없습니다")
        replacements.extend(_checked_text_replacements(axis.get("completion"),change,aid,"observation"))
    for row, field, text in replacements:
        row[field] = text
    return len(replacements)


def _apply_lane_step_texts(doc: dict, per_lane: dict) -> int:
    """같은 lane과 단계의 text만 정정한다. 단계 수·순서·근거·주체를 유지한다."""
    if not isinstance(per_lane, dict):
        raise SystemExit("lane_step_texts는 lane id를 키로 하는 객체여야 합니다")
    replacements = []
    for lid, change in per_lane.items():
        matches = [lane for lane in doc.get("procedure_lanes", []) if lane.get("id") == lid]
        if len(matches) != 1:
            raise SystemExit(f"정정할 절차 `{lid}`가 정확히 하나여야 합니다")
        replacements.extend(_checked_text_replacements(matches[0].get("steps"),change,lid,"text"))
    for row, field, text in replacements:
        row[field] = text
    return len(replacements)


def _apply_lane_artifact_mentions(doc: dict, per_lane: dict) -> int:
    """Change only explicitly anchored mention roles after checking full steps."""
    if not isinstance(per_lane, dict):
        raise SystemExit("lane_artifact_mentions must be a lane-id object")
    replacements = []
    for lid, change in per_lane.items():
        matches = [lane for lane in doc.get("procedure_lanes", []) if lane.get("id") == lid]
        if len(matches) != 1:
            raise SystemExit(f"exactly one lane required: {lid}")
        rows = matches[0].get("steps")
        if (not isinstance(change, dict) or set(change) != {"expected_count", "rows"}
                or type(change["expected_count"]) is not int or not isinstance(rows, list)
                or len(rows) != change["expected_count"] or not isinstance(change["rows"], list)
                or not change["rows"]):
            raise SystemExit("artifact mention step count or edit contract mismatch")
        seen = set()
        for edit in change["rows"]:
            if not isinstance(edit, dict) or set(edit) != {"row", "expected", "artifact_mentions"}:
                raise SystemExit("artifact mention edit has unknown or missing fields")
            number = edit["row"]
            if (type(number) is not int or not 1 <= number <= len(rows) or number in seen
                    or not isinstance(edit["expected"], dict) or rows[number - 1] != edit["expected"]):
                raise SystemExit("artifact mention step identity or previous value mismatch")
            seen.add(number)
            candidate = {**rows[number - 1], "artifact_mentions": edit["artifact_mentions"]}
            try:
                plan_doc.artifact_nonuse_spans(candidate)
            except ValueError as exc:
                raise SystemExit(str(exc)) from None
            replacements.append((rows[number - 1], edit["artifact_mentions"]))
    for row, mentions in replacements:
        row["artifact_mentions"] = mentions
    return len(replacements)


def _apply_lane_step_participants(doc: dict, per_lane: dict) -> int:
    """Correct actor/peer only; preserve the entire reviewed step otherwise."""
    if not isinstance(per_lane, dict):
        raise SystemExit("lane_step_participants must be a lane-id object")
    replacements = []
    actors = normative_actors()
    for lid, change in per_lane.items():
        matches = [lane for lane in doc.get("procedure_lanes", []) if lane.get("id") == lid]
        if len(matches) != 1:
            raise SystemExit(f"exactly one lane required: {lid}")
        if (not isinstance(change, dict) or set(change) != {"expected_count", "rows"}
                or not isinstance(change["rows"], list) or not change["rows"]):
            raise SystemExit("participant edit contract mismatch")
        for edit in change["rows"]:
            if (not isinstance(edit, dict) or set(edit) != {"row", "expected", "actor", "peer"}
                    or not isinstance(edit["actor"], str) or edit["actor"] not in actors
                    or not isinstance(edit["peer"], str) or edit["peer"] and edit["peer"] not in actors):
                raise SystemExit("participant edit requires declared actor/peer and no other fields")
        actor_change = {"expected_count": change["expected_count"], "rows": [
            {key: edit[key] for key in ("row", "expected", "actor")} for edit in change["rows"]]}
        checked = _checked_text_replacements(matches[0].get("steps"), actor_change, lid, "actor")
        for (row, _, actor), edit in zip(checked, change["rows"]):
            replacements.append((row, actor, edit["peer"]))
    for row, actor, peer in replacements:
        row["actor"], row["peer"] = actor, peer
    return len(replacements)


def _apply_bounds_deduplicate(doc: dict, per_axis: dict) -> int:
    """검토한 전체 값 행이 일치할 때 모든 필드가 같은 중복만 제거한다."""
    if not isinstance(per_axis, dict):
        raise SystemExit("axis_bounds_deduplicate는 축별 기존 bounds 전체 배열이어야 합니다")
    changes = []
    count = 0
    for aid, expected in per_axis.items():
        axis = (doc.get("axes") or {}).get(aid)
        if (not isinstance(axis, dict) or not isinstance(expected, list)
                or any(not isinstance(row, dict) for row in expected)
                or axis.get("bounds") != expected):
            raise SystemExit(f"축 `{aid}`의 전체 값 행이 검토 당시와 다릅니다")
        unique = []
        for row in expected:
            if row not in unique:
                unique.append(row)
        if len(unique) == len(expected):
            raise SystemExit(f"축 `{aid}`에 모든 필드가 같은 중복 값 행이 없습니다")
        count += len(expected) - len(unique)
        changes.append((axis, unique))
    for axis, unique in changes:
        axis["bounds"] = unique
    return count


def _apply_bounds_corrections(doc: dict, per_axis: dict) -> int:
    """전체 행·개수를 확인하고 값 설명/신규성만 정정한다. 근거·수치·주체는 유지한다."""
    if not isinstance(per_axis, dict):
        raise SystemExit("axis_bounds_corrections는 축별 정정 객체여야 합니다")
    changes = []
    for aid, change in per_axis.items():
        axis = (doc.get("axes") or {}).get(aid)
        rows = axis.get("bounds") if isinstance(axis, dict) else None
        if (not isinstance(change, dict) or set(change) != {"expected_count", "rows"}
                or type(change["expected_count"]) is not int or not isinstance(rows, list)
                or len(rows) != change["expected_count"] or not isinstance(change["rows"], list)
                or not change["rows"]):
            raise SystemExit(f"축 `{aid}`의 값 행 수·정정 계약이 맞지 않습니다")
        seen = set()
        for edit in change["rows"]:
            if not isinstance(edit, dict) or set(edit) != {"row", "expected", "changes"}:
                raise SystemExit("값 정정은 row, expected, changes만 허용합니다")
            number, fields = edit["row"], edit["changes"]
            if (type(number) is not int or not 1 <= number <= len(rows) or number in seen
                    or not isinstance(edit["expected"], dict) or rows[number - 1] != edit["expected"]
                    or not isinstance(fields, dict) or not fields
                    or set(fields) - {"unit", "novelty"}
                    or ("unit" in fields and (not isinstance(fields["unit"], str) or not fields["unit"].strip()))
                    or ("novelty" in fields and not isinstance(fields["novelty"], dict))):
                raise SystemExit(f"축 `{aid}`의 값 정정 행·기존 값·허용 필드가 맞지 않습니다")
            seen.add(number)
            novelty = fields.get("novelty")
            if novelty is not None and (not novelty or set(novelty) - {"verdict", "a", "b", "rule", "comparison"}
                    or not isinstance(novelty.get("verdict"), str)
                    or novelty["verdict"] not in plan_doc.judgment_verdicts("value_novelty")
                    or any(key in novelty and (not isinstance(novelty[key], str) or not novelty[key].strip())
                           for key in ("a", "b", "rule"))):
                raise SystemExit(f"축 `{aid}`의 신규성 설명 필드가 맞지 않습니다")
            changes.append((rows[number - 1], fields))
    for row, fields in changes:
        row.update(fields)
    return len(changes)


def _apply_axis_premises(doc: dict, per_axis: dict) -> int:
    """검토한 전제 배열이 일치할 때 동일 개수의 문구로 교체한다."""
    if not isinstance(per_axis, dict):
        raise SystemExit("axis_premises는 축별 전제 정정 객체여야 합니다")
    changes = []
    for aid, edit in per_axis.items():
        axis = (doc.get("axes") or {}).get(aid)
        if (not isinstance(axis, dict) or not isinstance(edit, dict)
                or set(edit) != {"expected", "replacement"}
                or not isinstance(edit["expected"], list) or axis.get("premise") != edit["expected"]
                or not isinstance(edit["replacement"], list)
                or len(edit["replacement"]) != len(edit["expected"])
                or any(not isinstance(text, str) or not text.strip() for text in edit["replacement"])):
            raise SystemExit(f"축 `{aid}`의 전제 정정 계약이 맞지 않습니다")
        changes.append((axis, edit["replacement"]))
    for axis, replacement in changes:
        axis["premise"] = replacement
    return len(changes)


def _apply_open_decision_corrections(doc: dict, edit: dict) -> int:
    """동일 질문 수·담당을 유지하며 원문 대조로 질문·사유·근거를 정정한다."""
    if edit == {}:
        return 0
    if (not isinstance(edit, dict) or set(edit) != {"expected", "replacement"}
            or not isinstance(edit["expected"], list) or doc.get("open_decisions") != edit["expected"]
            or not isinstance(edit["replacement"], list)
            or len(edit["replacement"]) != len(edit["expected"])):
        raise SystemExit("미결 질문의 기존 배열·동일 개수 정정 계약이 맞지 않습니다")
    why_kinds = plan_doc.judgment_kind("open")["why_kinds"]
    count = 0
    for before, after in zip(edit["expected"], edit["replacement"]):
        if (not isinstance(before, dict) or not isinstance(after, dict) or set(before) != set(after)
                or any(before[key] != after[key] for key in before if key not in {"question", "why_kind", "evidence"})
                or not isinstance(after.get("question"), str) or not after["question"].strip()
                or not isinstance(after.get("why_kind"), str) or after["why_kind"] not in why_kinds
                or not isinstance(after.get("evidence"), list) or not after["evidence"]
                or any(not isinstance(cid, str) or not cid.strip() for cid in after["evidence"])
                or len(set(after["evidence"])) != len(after["evidence"])):
            raise SystemExit("미결 질문은 기존 담당을 유지하며 질문·사유·실제 근거만 정정합니다")
        count += before != after
    doc["open_decisions"] = edit["replacement"]
    return count


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", required=True, help="앞 케이스 디렉토리")
    ap.add_argument("--to", dest="dst", required=True, help="다음 케이스 디렉토리")
    ap.add_argument("--delta", required=True, help="승격 델타 JSON")
    ap.add_argument("--in-place", action="store_true", help="동결되지 않은 현행 입력에 같은 case-id 델타 적용")
    ap.add_argument("--expected-sha256", help="--in-place 입력의 검토 당시 SHA256")
    a = ap.parse_args()

    src = Path(a.src) / "synthesis.json"
    dst_dir = Path(a.dst)
    original = src.read_bytes()
    doc = json.loads(original.decode("utf-8"))
    delta = json.loads(Path(a.delta).read_text(encoding="utf-8"))
    if a.in_place:
        if (src.is_symlink() or Path(a.src).is_symlink() or dst_dir.is_symlink()
                or src.resolve() != (dst_dir / "synthesis.json").resolve()):
            ap.error("--in-place는 심볼릭 링크가 아닌 같은 입력 디렉터리를 --from/--to로 지정해야 합니다")
        if a.expected_sha256 != hashlib.sha256(original).hexdigest():
            ap.error("현행 입력 SHA256이 검토 당시 값과 다릅니다")
    elif a.expected_sha256:
        ap.error("--expected-sha256은 --in-place와 함께 사용합니다")

    got = str(doc.get("case_id") or "")
    want = str(delta.get("from_case_id") or "")
    if got != want:
        raise SystemExit(f"{src} case_id={got!r} — 델타가 선언한 승격 전 케이스는 {want!r}")

    supported = {"from_case_id", "case_id", "lane_reorder", "lane_preconditions",
                 "axis_actions_add", "row_actors", "bounds_novelty", "axis_open_items",
                 "glossary_meanings", "axis_completion_observations", "lane_step_texts", "axis_bounds_deduplicate",
                 "axis_bounds_corrections", "axis_premises", "open_decision_corrections", "open_decisions",
                 "lane_artifact_mentions", "lane_step_participants"}
    unknown = set(delta) - supported
    if unknown:
        raise SystemExit(f"지원하지 않는 승격 델타 항목: {sorted(unknown)}")
    try:
        validate_case_id(got)
        next_id = validate_case_id(delta.get("case_id"))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    if a.in_place and next_id != got:
        raise SystemExit("--in-place는 현행 case_id를 유지해야 합니다")
    if not a.in_place and next_id == got:
        raise SystemExit("다음 케이스는 원 케이스와 다른 case_id를 사용해야 합니다")
    doc["case_id"] = next_id
    rep = {
        "reorder": _apply_reorder(doc, delta.get("lane_reorder") or {}),
        "preconditions": _apply_preconditions(doc, delta.get("lane_preconditions") or {}),
        "actions_added": _apply_actions(doc, delta.get("axis_actions_add") or {}),
        "row_actors": _apply_row_actors(doc, delta.get("row_actors") or {}),
        "bounds_novelty": _apply_bounds_novelty(doc, delta.get("bounds_novelty") or {}),
        "open_item_axes": _apply_open_items(doc, delta.get("axis_open_items", {})),
        "glossary_meanings": _apply_glossary_meanings(doc, delta.get("glossary_meanings", {})),
        "completion_observations": _apply_completion_observations(
            doc, delta.get("axis_completion_observations", {})),
        "lane_step_texts": _apply_lane_step_texts(doc, delta.get("lane_step_texts", {})),
        "lane_artifact_mentions": _apply_lane_artifact_mentions(doc, delta.get("lane_artifact_mentions", {})),
        "lane_step_participants": _apply_lane_step_participants(doc, delta.get("lane_step_participants", {})),
        "bounds_duplicates_removed": _apply_bounds_deduplicate(
            doc, delta.get("axis_bounds_deduplicate", {})),
        "bounds_corrected": _apply_bounds_corrections(doc, delta.get("axis_bounds_corrections", {})),
        "premise_axes": _apply_axis_premises(doc, delta.get("axis_premises", {})),
        "open_decisions_corrected": _apply_open_decision_corrections(
            doc, delta.get("open_decision_corrections", {})),
    }
    if delta.get("open_decisions"):
        doc.setdefault("open_decisions", []).extend(delta["open_decisions"])
        rep["open_decisions"] = len(delta["open_decisions"])

    if a.in_place:
        # 협력 writer를 직렬화하고 게시 직전 바이트도 대조한다.
        with src.open("rb") as stream:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            if stream.read() != original or src.read_bytes() != original:
                raise SystemExit("현행 입력이 델타 적용 중 바뀌었습니다")
            write_json_atomic(src, doc)
        print(json.dumps(rep, ensure_ascii=False))
        return 0

    try:
        dst_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        raise SystemExit(f"기존 케이스를 보존합니다. 새 --to 디렉토리를 지정하세요: {dst_dir}") from None
    out = dst_dir / "synthesis.json"
    try:
        write_json_atomic(out, doc, overwrite=False)
    except BaseException:
        # 실패한 새 디렉터리가 재시도를 막지 않게 한다. 다른 파일이 생겼으면 보존한다.
        with suppress(OSError):
            dst_dir.rmdir()
        raise
    def rel(path):
        try:
            return Path(path).resolve().relative_to(PROJECT_ROOT)
        except ValueError:
            return Path(path).resolve()
    print(f"{rel(out)} ← {rel(src)} + {Path(a.delta).name}")
    print(json.dumps(rep, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
