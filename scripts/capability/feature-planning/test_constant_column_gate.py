#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_constant_column_gate.py — 상수 열 게이트의 반증 하네스.

Spec: docs/capability/feature-planning/steps/layer_axis_map.yaml (`table_rendering.constant_column`)
Ontology: n/a (검증 도구의 검증 도구)

무엇을 확인하는가
  정상 입력에서 판정 행의 PASS를 확인하고, 결함을 넣은 입력에서 해당 행의 FAIL을 확인한다.
  기준 문서는 `synthesize._table`로 생성하여 렌더러의 상수 열 접기와 공용 파서의 복원을
  함께 대조한다.

사용:
    python3 test_constant_column_gate.py

exit 0 = 판정 행 전부가 양방향으로 확인됨, exit 1 = 확인되지 않은 행이 있음.
LLM 호출: 0건.

## Changelog
- 1.1.0: 세 원장 계약 표의 상수 열을 접어도 공용 파서가 모든 열·값을 정확히 복원하는지 확인.
- 1.0.0: 최초 — blocking 3행 + advisory 1행 + 표 0건 가드.
"""
from __future__ import annotations

__version__ = "1.1.0"

import copy
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_doc  # noqa: E402
import synthesize  # noqa: E402
import check_feature_constant_column as gate  # noqa: E402


def verdict_of(rows: list, name: str):
    for check, _tier, status, detail in rows:
        if check == name:
            return status, detail
    return None, ""


# ---------------------------------------------------------------------------
# 실제 렌더러로 생성하는 기준 문서
# ---------------------------------------------------------------------------

def plain_column() -> str:
    """일반 열 접기 시험에 사용할 열 이름을 반환한다.

    판정 열은 별도의 불변식 문장으로 변환되므로 일반 열 접기와 구분해야 한다.
    fixture의 열 이름이 판정 열로 선언되면 fixture를 갱신하도록 거절한다.
    """
    name = "단위"
    if name in plan_doc.verdict_column_names():
        raise SystemExit(f"픽스처의 평범한 열 `{name}` 이 선언에서 판정 열이 됐다 — "
                         "접기 기준선이 판정 상수 분기로 샌다. 픽스처 열 이름을 바꿔야 한다")
    return name


def baseline_pages() -> dict:
    """값이 다른 열, 상수 열, 원장 계약 표가 있는 정상 문서를 실제 렌더러로 생성한다."""
    ct = plan_doc.ledger_table("chunk")
    lines = ["# 기준 지면", ""]
    lines += ["## 갈리는 표", ""]
    lines += synthesize._table(["이름", "값"], "ll",
                               [["a", "1"], ["b", "2"], ["c", "3"]])
    lines += ["## 접힌 표 — 상수 열이 하나 있었다", ""]
    lines += synthesize._table(["이름", plain_column(), "비고"], "lll",
                               [["a", "같음", "x"], ["b", "같음", "y"], ["c", "같음", "z"]])
    lines += ["## 계약 표", ""]
    lines += synthesize._table(ct["columns"], ct["align"], fold=False,
                               rows=[[i, f"주장{i}", f"`c{i}`", f"본문{i}", f"조건{i}",
                                      f"자리{i}"] for i in (1, 2, 3)])
    return {"01_plan.md": "\n".join(lines) + "\n"}


def write_pages(dest: Path, pages: dict) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    for rel, text in pages.items():
        tgt = dest / rel
        tgt.parent.mkdir(parents=True, exist_ok=True)
        tgt.write_text(text, encoding="utf-8")
    return dest


# ---------------------------------------------------------------------------
# 변이
# ---------------------------------------------------------------------------

def m_constant_column(pages: dict) -> str:
    """모든 행의 값이 같은 일반 열을 접지 않은 표를 추가한다."""
    pages["01_plan.md"] += (
        "\n## 되풀이하는 표\n\n"
        "| 이름 | feature release 범위 |\n| --- | --- |\n"
        "| a | Rel-18 ~ Rel-19 |\n| b | Rel-18 ~ Rel-19 |\n| c | Rel-18 ~ Rel-19 |\n\n")
    return "상수 열을 그대로 세운 표 1건(3행)"


def m_constant_verdict(pages: dict) -> str:
    """모든 행의 판정 값이 같은 표를 추가해 판정 열 제약을 검사한다."""
    col = sorted(gate.verdict_columns())[0]
    pages["01_plan.md"] += (
        f"\n## 떨어질 수 없는 판정 표\n\n| 이름 | {col} |\n| --- | --- |\n"
        "| a | 번호 순서가 종속과 일치 |\n| b | 번호 순서가 종속과 일치 |\n"
        "| c | 번호 순서가 종속과 일치 |\n\n")
    return f"판정 열 `{col}` 이 한 종류뿐인 표 1건(3행)"


def m_fold_note_stale(pages: dict) -> str:
    """상수 열을 접었다는 설명과 해당 열을 그대로 포함한 표를 함께 추가한다."""
    note = str(plan_doc.constant_column()["note_form"]).format(column="판정", value="같음")
    pages["01_plan.md"] += (
        f"\n## 접었다고 적고 열은 남긴 표\n\n> {note}\n\n"
        "| 이름 | 판정 |\n| --- | --- |\n"
        "| a | 같음 |\n| b | 같음 |\n| c | 같음 |\n\n")
    return "접기 문구가 가리키는 열을 뒤 표에 되돌림"


def m_contract_constant(pages: dict) -> str:
    """원장 계약 표의 한 열을 상수로 만들어 advisory 판정의 FAIL을 확인한다."""
    ct = plan_doc.ledger_table("chunk")
    rows = [[i, f"주장{i}", f"`c{i}`", f"본문{i}", "근거 못 찾음", f"자리{i}"] for i in (1, 2, 3)]
    body = "\n".join(synthesize._table(ct["columns"], ct["align"], fold=False, rows=rows))
    pages["01_plan.md"] += "\n## 계약 표 — 상수 열\n\n" + body + "\n"
    return "계약 표 `chunk` 의 조건 열을 한 값으로 채움"


MUTATIONS = [
    ("행을 가르지 않는 열을 세운 표", "table.constant_column", "blocking", m_constant_column),
    ("떨어질 수 없는 판정 표", "table.constant_verdict", "blocking", m_constant_verdict),
    ("접기 문구와 표가 어긋난 자리", "table.fold_note_consistent", "blocking", m_fold_note_stale),
    ("계약 표의 상수 열", "table.contract_constant_column", "advisory", m_contract_constant),
]


def parser_reload_probes() -> list:
    """선언 변경·복구와 코드 예시를 실제 렌더러/공용 파서로 확인한다."""
    results = []
    original = copy.deepcopy(plan_doc.axis_map())
    first = copy.deepcopy(original)
    first["review_table"] = {"columns": ["이름", "리뷰조건", "이전값"]}
    second = copy.deepcopy(first)
    second["review_table"]["columns"][-1] = "새값"
    second["table_rendering"]["constant_column"]["note_form"] = (
        "변경된 표에서 «{column}» 열의 값은 {value}.")
    second["evidence_ledger"]["normative_tree"].update(
        line_pattern=r"^X([0-9]+)>", depth_group=1)
    for label, declaration in (("기존", first), ("변경", second), ("복구", first)):
        with patch.object(plan_doc, "axis_map", return_value=declaration):
            cols = declaration["review_table"]["columns"]
            rows = [["A", "조건1", "같은값"], ["B", "조건2", "같은값"]]
            rendered = synthesize._table(cols, "lll", rows=rows)
            visible = list(gate.tables("\n".join(rendered)))
            restored = plan_doc.tables(rendered)
            good = (len(visible) == len(restored) == 1
                    and len(visible[0][1]) == 2
                    and restored[0]["columns"] == cols
                    and restored[0]["rows"] == rows)
            results.append((good, f"{label} 선언의 접은 표 복원", "parser.reload", str(good)))
            body, expected = ("X2> 조건\n2> 이전형식", [2, None]) if label == "변경" else (
                "2> 조건\nX2> 다른형식", [2, None])
            good = plan_doc.tree_depths(body) == expected
            results.append((good, f"{label} 선언의 트리 형식", "parser.reload", str(good)))
    with patch.object(plan_doc, "axis_map", return_value=first):
        old = tuple(first["review_table"]["columns"])
        plan_doc.declared_column_shapes()
        first["review_table"]["columns"][-1] = "직접수정값"
        current = tuple(first["review_table"]["columns"])
        shapes = plan_doc.declared_column_shapes()
        good = current in shapes and old not in shapes
        results.append((good, "같은 선언 객체의 열 수정", "parser.reload", str(good)))
    good = plan_doc.axis_map() == original
    results.append((good, "실제 선언 파일과 로드 결과 보존", "parser.reload", str(good)))
    with tempfile.TemporaryDirectory(prefix="spectra-parser-contract-") as tmp:
        path = Path(tmp) / "example.md"
        for fence in ("```markdown", "~~~markdown"):
            close = fence[:3]
            path.write_text(
                f"{fence}\n## 예시조어 [SPECTRA-coined]\n**(a) 예시항목**\n{close}\n"
                "## 실제조어 [SPECTRA-coined]\n**(b) 실제항목**\n", encoding="utf-8")
            with patch.object(plan_doc, "GLOSSARY_PATH", path), patch.object(
                    plan_doc, "SECTION_DOCTRINE_PATH", path):
                good = plan_doc.glossary_coined_terms() == [("실제조어", 5)]
                results.append((good, f"{fence} 용어집 예시 제외", "parser.fence", str(good)))
                good = plan_doc.doctrine_labels() == ["실제항목"]
                results.append((good, f"{fence} 섹션 계약 예시 제외", "parser.fence", str(good)))
    return results


def main() -> int:
    print(f"=== test_constant_column_gate v{__version__} ===")
    work = Path(tempfile.mkdtemp(prefix="constcol_gate_"))
    try:
        base_pages = baseline_pages()
        base_dir = write_pages(work / "baseline", base_pages)
        base_rows = gate.check_case(base_dir)

        print("\n=== baseline (렌더러가 낸 정상 지면) ===")
        ok = True
        for check, _tier, status, detail in base_rows:
            good = status in ("PASS",)
            ok = ok and good
            print(f"  [{'OK' if good else 'BROKEN'}] {check}: {status}")
            if not good:
                print(f"        {detail[:200]}")
        if not ok:
            print("\n정상 입력이 전부 PASS 가 아니다. 변이 확인은 무효 — 렌더러부터 봐야 한다.")
            return 1

        results = parser_reload_probes()
        print("\n=== 선언 변경·복구와 문서 예시 경계 ===")
        for good, name, _check, _detail in results:
            print(f"  [{'PASS' if good else '실패'}] {name}")
        print("\n=== 읽기 실패와 코드 예시 경계 ===")
        unread = base_dir / "02_unread.md"
        unread.write_text("추가 문서", encoding="utf-8")
        original_read = Path.read_text
        for failure in (PermissionError("permission fixture"),
                        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid fixture")):
            def fail_one(path, *args, **kwargs):
                if path == unread:
                    raise failure
                return original_read(path, *args, **kwargs)
            with patch.object(Path, "read_text", fail_one):
                status, _ = verdict_of(gate.check_case(base_dir), "table.constant_column")
            good = status == "FAIL"
            results.append((good, type(failure).__name__, "table.constant_column", status))
            print(f"  [{'PASS' if good else '실패'}] {type(failure).__name__} → {status}")
        unread.unlink()
        recovered = gate.check_case(base_dir)
        good = recovered == base_rows == gate.check_case(base_dir)
        results.append((good, "읽기 복구 후 반복 동일", "table.constant_column", str(good)))
        for fence in ("```markdown", "~~~markdown"):
            example = copy.deepcopy(base_pages)
            m_constant_column(example)
            m_fold_note_stale(example)
            close = fence[:3]
            text = f"{fence}\n{example['01_plan.md']}\n{close}\n"
            example_dir = write_pages(work / close.replace('`', 'tick'), {"example.md": text})
            rows = gate.check_case(example_dir)
            good = gate.vacuous(rows) and all(s == "SKIP" for _, _, s, _ in rows)
            results.append((good, "코드 울타리의 표와 접기 예시는 검사 대상에서 제외", fence, str(good)))
            print(f"  [{'PASS' if good else '실패'}] {fence} 예시 → 검사 대상 0건")
        print("\n=== 원장 표의 접기와 복원 ===")
        for name in sorted(plan_doc.constant_column_contract_tables()):
            ct = plan_doc.ledger_table(name)
            original = [[f"{ci}:{ri}" for ci in range(len(ct["columns"]))]
                        for ri in (1, 2, 3)]
            original[0][-1] = original[1][-1] = original[2][-1] = "같은 자리"
            rendered = synthesize._table(ct["columns"], ct["align"], rows=original)
            visible = list(gate.tables("\n".join(rendered)))
            restored = plan_doc.tables(rendered)
            good = (len(visible) == len(restored) == 1
                    and len(visible[0][1]) == len(ct["columns"]) - 1
                    and restored[0]["columns"] == ct["columns"]
                    and restored[0]["rows"] == original)
            results.append((good, f"원장 {name} 값·열 순서·행 전량 복원",
                            "ledger.fold_roundtrip", str(good)))
            print(f"  [{'PASS' if good else '실패'}] {name} — 접힌 위치 값도 모든 행에서 복원")
        print("\n=== 변이 ===")
        for name, expect, tier, fn in MUTATIONS:
            pages = copy.deepcopy(base_pages)
            what = fn(pages)
            changed = pages != base_pages
            d = write_pages(work / expect.replace(".", "_"), pages)
            rows = gate.check_case(d) if changed else []
            status, detail = verdict_of(rows, expect)
            good = changed and status == "FAIL"
            results.append((good, name, expect, status if changed else "무효(변이 미적용)"))
            print(f"  [{'PASS' if good else '실패'}] {name} ({tier}) — {what}")
            print(f"        기대 {expect}=FAIL · 실제 {status if changed else '변이 미적용'}")
            if good:
                print(f"        {detail[:160]}")

        print("\n=== 표 0건 가드 ===")
        # 표가 없는 문서의 blocking 판정은 모두 SKIP이며 vacuous가 참이어야 한다.
        # 정상 기준 문서는 vacuous가 거짓인지 함께 확인해 실제 검사와 미검증을 구분한다.
        empty = write_pages(work / "no_tables", {"01_plan.md": "# 표 없음\n\n본문만 있다.\n"})
        guard_rows = gate.check_case(empty)
        guard_vac = gate.vacuous(guard_rows)
        base_vac = gate.vacuous(base_rows)
        guard_ok = (guard_vac and not base_vac
                    and all(s == "SKIP" for _c, t, s, _d in guard_rows if t == "blocking"))
        results.append((guard_ok, "표 0건인 지면을 통과로 접지 않는다",
                        "case.nothing_adjudicated",
                        f"무검증={guard_vac} · 통제군 무검증={base_vac}"))
        print(f"  [{'PASS' if guard_ok else '실패'}] 표 0건인 지면 — "
              f"blocking 전부 SKIP ∧ 무검증={guard_vac} ∧ 통제군 무검증={base_vac}")

        n_bad = sum(1 for good, *_ in results if not good)
        print(f"\n[요약] 판정 행 {len(results)}종 확인 — "
              f"양방향 확인 {len(results) - n_bad}종, 미확인 {n_bad}종")
        if n_bad:
            for good, name, expect, got in results:
                if not good:
                    print(f"  미확인: {expect} ({name}) — 실제 {got}")
            return 1
        print("모든 판정 행이 깨진 입력에서 붉어지고 정상 입력에서 통과한다.")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
