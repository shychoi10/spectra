#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""표기 게이트의 정상·위반·오검출 사례를 대조한다.

blocking 검사별 위반 입력에서 대응 FAIL이 나오는지, 정상 입력에서 PASS가 나오는지
확인한다. 조어의 단어 경계, 단어집 자기기술, 다른 케이스 선언의 SKIP,
계약 산출물 전체의 검사 범위도 합성 사례로 확인한다."""
from __future__ import annotations

import copy
import importlib
import pathlib
import shutil
import sys
import tempfile
from unittest.mock import patch

import yaml

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import check_feature_translation_lexicon as gate  # noqa: E402
import plan_doc  # noqa: E402

CONTROL_BODY = """# 검사용 본문

단말은 설정을 확인한다. 망은 메시지를 보고 조건을 판정한다.
절차 단계마다 근거를 적는다. 표준 문서의 절을 참조한다.
"""


def _assert_control_is_clean() -> None:
    """정상 입력 본문을 현재 단어집과 대조하고 금지 조어가 있으면 해당 용어를 보고한다."""
    doc = yaml.safe_load(gate.LEXICON.read_text(encoding="utf-8"))
    verdict = {t["term"]: t["verdict"] for t in (doc.get("terms") or [])}
    stems = plan_doc.body_stems(CONTROL_BODY)
    bad = sorted((st, verdict[st]) for st in stems
                 if verdict.get(st) in ("생산자어휘", "과번역"))
    unjudged = sorted(st for st in stems if st not in verdict)
    if bad or unjudged:
        raise SystemExit(
            "통제군 본문이 단어집과 어긋난다 — 변이 확인 이전의 문제다.\n"
            f"  고칠 표기: {bad or '없음'}\n"
            f"  판정 없는 표기: {unjudged or '없음'}\n"
            "  단어집이 일반어로 판정한 낱말로 바꾸십시오.")


_assert_control_is_clean()


def run(case: pathlib.Path) -> dict:
    """검사 이름 → 상태."""
    return {c: s for c, _, s, _ in gate.check(case)}


def make_case(root: pathlib.Path, body: str | None = None, extra: dict | None = None) -> pathlib.Path:
    """검사 범위에서 빠지는 산출물이 없도록 계약에 선언된 파일을 모두 만든다."""
    case = root / "case"
    case.mkdir(parents=True, exist_ok=True)
    texts = {n: CONTROL_BODY for n in plan_doc.audience_body_files()}
    if body is not None:
        texts[plan_doc.PLAN_NAME] = body
    texts.update(extra or {})
    for name, text in texts.items():
        (case / name).write_text(text, encoding="utf-8")
    return case


def axis_copy(root: pathlib.Path, mutate=None) -> pathlib.Path:
    """축 지도 사본. 변이는 선언 쪽 결함을 세울 때만 쓴다."""
    doc = yaml.safe_load(gate.AXIS_MAP.read_text(encoding="utf-8"))
    doc = copy.deepcopy(doc)
    if mutate:
        mutate(doc)
    root.mkdir(parents=True, exist_ok=True)
    p = root / "axis.yaml"
    p.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return p


def lexicon_copy(root: pathlib.Path, edits: list, src: pathlib.Path | None = None) -> pathlib.Path:
    """구획 머리 주석의 건수 표기를 보존하도록 단어집을 텍스트로 복사한다."""
    text = (src or gate.LEXICON).read_text(encoding="utf-8")
    for old, new in edits:
        assert text.count(old) == 1, f"고칠 줄이 {text.count(old)}건: {old!r}"
        text = text.replace(old, new, 1)
    root.mkdir(parents=True, exist_ok=True)
    p = root / "lexicon.yaml"
    p.write_text(text, encoding="utf-8")
    return p


def source_lines() -> tuple:
    """현재 단어집의 source 선언 두 줄을 읽는다. 시험에 별도 값을 고정하지 않는다."""
    doc = yaml.safe_load(gate.LEXICON.read_text(encoding="utf-8"))
    src = doc.get("source") or {}
    return f"  case: {src.get('case')}", f"  stems_in_body: {src.get('stems_in_body')}"


def sanitize(doc: dict) -> None:
    """통제군을 만들기 위해 anchor_absent_surface에 포함된 금지 조어를 교체한다."""
    tbl = ((doc.get("completion_criteria") or {}).get("table") or {})
    if "anchor_absent_surface" in tbl:
        tbl["anchor_absent_surface"] = "해당 없음"


def main() -> int:
    original_axis, original_lexicon = gate.AXIS_MAP, gate.LEXICON
    work = pathlib.Path(tempfile.mkdtemp(prefix="lexgate-"))
    rows = []          # (이름, 무엇을 세웠나, 기대, 실제, 변이가 입력을 바꿨나)
    try:
        clean_axis = axis_copy(work, sanitize)
        gate.AXIS_MAP = clean_axis

        # 통제군 — 멀쩡한 입력에서 전부 PASS 여야 한다(0건 통과가 아니라 판정한 통과).
        # 자기기술 대조가 SKIP 으로 빠지면 통제군이 '판정한 통과' 가 아니게 되므로, 사본의
        # source 를 이 케이스에 맞춰 두 행 모두 실제 판정이 나게 세운다.
        case = make_case(work, CONTROL_BODY)
        ctl_stems = len(plan_doc.body_stems(
            "\n".join((case / n).read_text(encoding="utf-8")
                      for n in plan_doc.audience_body_files())))
        real_lexicon = gate.LEXICON
        case_line, stems_line = source_lines()
        gate.LEXICON = lexicon_copy(work / "ctl", [
            (case_line, f"  case: {case.name}"),
            (stems_line, f"  stems_in_body: {ctl_stems}"),
        ])
        ctl = run(case)
        rows.append(("통제군", "판정된 낱말만 쓴 본문 + 깨끗한 선언",
                     "전부 PASS", ctl, True))

        original_load = gate._load
        for invalid in (None, "", " ", True, ["일반어"]):
            def invalid_verdict(path):
                doc = original_load(path)
                if path == gate.LEXICON:
                    term = next(t for t in doc["terms"] if t["term"] == "검사")
                    term["verdict"] = invalid
                return doc
            with patch.object(gate, "_load", invalid_verdict):
                result = run(case)
            rows.append(("lexicon.every_stem_adjudicated(판정값)",
                         f"단어 행은 있고 판정값은 {invalid!r}", "FAIL", result, True))

        gate.LEXICON = real_lexicon

        # 1) 단어집 부재
        keep, gate.LEXICON = gate.LEXICON, work / "없는단어집.yaml"
        rows.append(("lexicon.present", "단어집 파일을 치운다", "FAIL",
                     run(case), not gate.LEXICON.exists()))
        gate.LEXICON = keep

        # 2) 판정 없는 새 표기
        mut = CONTROL_BODY + "\n갈래는 되짚기값으로 적는다.\n"
        rows.append(("lexicon.every_stem_adjudicated", "단어집에 없는 새 낱말을 심는다",
                     "FAIL", run(make_case(work / "m2", mut)), mut != CONTROL_BODY))

        # 3) 고치라고 판정된 표기 잔존
        mut = CONTROL_BODY + "\n근거 미확보 상태다.\n"
        rows.append(("lexicon.no_flagged_term_in_body", "생산자 어휘를 심는다",
                     "FAIL", run(make_case(work / "m3", mut)), "미확보" in mut))

        # 4) 금지 조어 — 접두사가 붙은 꼴(고쳐 낸 자리의 회귀 방어)
        mut = CONTROL_BODY + "\n이 판정은 Path 미결박이다.\n"
        rows.append(("lexicon.coined_term_boundary", "'미결박' — 접두사가 붙은 금지 조어",
                     "FAIL", run(make_case(work / "m4", mut)), "미결박" in mut))

        # 5) 선언된 독자 표기 자체가 금지 조어를 품는다
        gate.AXIS_MAP = axis_copy(work / "m5",
                                  lambda d: ((d["completion_criteria"]["table"]
                                              .update(anchor_absent_surface="Path 미결박"))))
        rows.append(("lexicon.declared_surface_clean", "선언 표기에 금지 조어를 넣는다",
                     "FAIL", run(case), True))
        gate.AXIS_MAP = clean_axis

        # 6) 오검출 반증 — 닮은꼴 한자어는 잡지 않는다
        mut = CONTROL_BODY + "\n압축 구간과 단축값은 그대로 둔다.\n"
        rows.append(("lexicon.coined_term_boundary(오검출)", "'압축'·'단축값' — 조어 아님",
                     "PASS", run(make_case(work / "m6", mut)), "압축" in mut))

        # 7) 형제 산출물 — 계약이 걸리는 다른 파일에 심어도 잡는가
        led = CONTROL_BODY + "\n이 판정은 Path 미결박이다.\n"
        c7 = make_case(work / "m7", extra={plan_doc.LEDGER_NAME: led})
        rows.append(("lexicon.coined_term_boundary(형제)",
                     "본문은 그대로 두고 원장에만 금지 조어를 심는다",
                     "FAIL", run(c7),
                     (c7 / plan_doc.LEDGER_NAME).read_text(encoding="utf-8") != CONTROL_BODY))

        # 8) 계약 산출물이 하나 비면 — 대상 0건을 통과로 읽지 않는가
        c8 = make_case(work / "m8")
        (c8 / plan_doc.LEDGER_NAME).unlink()
        rows.append(("body.readable", "계약 산출물 하나를 치운다", "FAIL",
                     run(c8), not (c8 / plan_doc.LEDGER_NAME).exists()))

        # 9) 구획 머리의 종수가 낡는다 — 손으로 적은 수가 행을 따라오지 못하는 자리
        head = next(l for l in real_lexicon.read_text(encoding="utf-8").splitlines()
                    if l.strip().startswith("# ──"))
        head_off = head.replace("종", "0종", 1)
        gate.LEXICON = lexicon_copy(work / "m9", [(head, head_off)], real_lexicon)
        rows.append(("lexicon.self_description_current", "구획 머리의 종수를 어긋내다",
                     "FAIL", run(case), head_off != head))

        # 10) source 의 계수가 낡는다
        rec = next(l for l in real_lexicon.read_text(encoding="utf-8").splitlines()
                   if l.startswith("  terms_recorded:"))
        gate.LEXICON = lexicon_copy(work / "m10", [(rec, "  terms_recorded: 1")], real_lexicon)
        rows.append(("lexicon.self_description_current(계수)", "terms_recorded 를 어긋내다",
                     "FAIL", run(case), rec != "  terms_recorded: 1"))

        # 11) 선언이 이 케이스를 가리키는데 어간 수가 다르다
        gate.LEXICON = lexicon_copy(work / "m11", [
            (case_line, f"  case: {case.name}"),
            (stems_line, "  stems_in_body: 999999"),
        ], real_lexicon)
        rows.append(("lexicon.self_description_stem_count", "이 케이스를 가리킨 채 수만 어긋내다",
                     "FAIL", run(case), stems_line != "  stems_in_body: 999999"))

        # 12) 다른 케이스에서 잰 수는 대조하지 않는다 — 그리고 **대조하지 않았다고 말한다**.
        #     조용한 PASS 로 새면 어간 수는 영영 검사받지 않는다.
        gate.LEXICON = lexicon_copy(work / "m12", [(case_line, "  case: 다른케이스")], real_lexicon)
        rows.append(("lexicon.self_description_stem_count(SKIP)",
                     "선언이 다른 케이스를 가리킨다", "SKIP", run(case),
                     case_line != "  case: 다른케이스"))

        # 케이스별 실측이 있으면 공유 source의 다른 케이스 계수와 섞지 않는다.
        marker = "\nterms:\n"
        docs = "\n".join(f"    - {n}" for n in plan_doc.audience_body_files())
        measurement = (f"\ncase_measurements:\n  {case.name}:\n    documents:\n{docs}\n"
                       f"    stems_in_body: {ctl_stems}\n")
        gate.LEXICON = lexicon_copy(work / "m13", [
            (marker, measurement + marker),
        ], real_lexicon)
        rows.append(("lexicon.self_description_stem_count(개별 실측)",
                     "다른 케이스 source를 보존하고 현재 케이스 실측을 선언", "PASS", run(case), True))
        gate.LEXICON = lexicon_copy(work / "m14", [
            (marker, measurement.replace(f"stems_in_body: {ctl_stems}",
                                         "stems_in_body: 999999") + marker),
        ], real_lexicon)
        rows.append(("lexicon.self_description_stem_count(개별 수 변이)",
                     "현재 케이스의 실측 수만 어긋낸다", "FAIL", run(case), True))
        gate.LEXICON = lexicon_copy(work / "m15", [
            (marker, measurement.replace(docs, "    - 01_feature_plan.md") + marker),
        ], real_lexicon)
        rows.append(("lexicon.self_description_stem_count(개별 범위 변이)",
                     "현재 케이스 실측에서 형제 산출물을 누락", "FAIL", run(case), True))
        gate.LEXICON = real_lexicon

        ok = 0
        print("=== 표기 게이트 반증 시험 ===")
        for name, what, expect, got, changed in rows:
            if name == "통제군":
                good = changed and all(s == "PASS" for s in got.values())
                detail = " · ".join(f"{k}={v}" for k, v in got.items())
            else:
                key = name.split("(")[0]
                good = changed and got.get(key) == expect
                detail = f"{key}={got.get(key)}"
            ok += 1 if good else 0
            print(f"  [{'확인' if good else '미확인'}] {name} — {what}")
            print(f"        기대={expect} · 실제={detail} · 입력이 바뀜={changed}")
        print(f"\n[요약] 변이 {len(rows)}건 중 반증 확인 {ok}건, 미확인 {len(rows) - ok}건")
        return 0 if ok == len(rows) else 1
    finally:
        gate.AXIS_MAP, gate.LEXICON = original_axis, original_lexicon
        importlib.reload(plan_doc)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
