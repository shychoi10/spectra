#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_absence_gate.py — 부재 표기 게이트의 정상·변형 입력 회귀 검사.

Spec: docs/capability/feature-planning/steps/layer_axis_map.yaml (`absence_vocabulary`)
Ontology: n/a (검증 도구의 검증 도구)

검사 범위
  `check_feature_absence_vocabulary.py`의 정상·변형 입력을 대조한다. 문서 결함은 해당 검사의
  FAIL을, 필수 선언을 비운 입력은 기대한 SKIP과 케이스 전체의 무검증 판정을 확인한다.

검사 방법
  마크다운 산출물 사본이나 메모리에 읽은 선언을 변경한 뒤 기대 판정과 비교한다. 각 변이가
  기준 입력을 실제로 바꾸었는지 확인하며 원본 케이스 파일은 유지한다. 선언과 캐시는 각 검사
  종료 시 복원·초기화하고 임시 문서 사본은 마지막에 삭제한다.

  기준 케이스는 인자로 지정할 수 있다. 생략하면 retrieval_log.json을 포함한 케이스 경로를
  정렬해 마지막 경로를 선택한다.

사용:
    python3 test_absence_gate.py                       # cases/ 내 조회 기록이 있는 경로를 정렬해 마지막 경로를 고른다
    python3 test_absence_gate.py --case-dir "path/to/case"

exit 0 = 이 파일의 모든 입력이 기대 판정과 일치, exit 1 = 불일치가 한 건 이상.
LLM 호출: 0건.

## Changelog
- 1.0.0: 최초 — blocking 판정 행 7종(지면 4 · 선언 3)에 대한 변이.
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import copy
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common  # noqa: E402
import plan_doc  # noqa: E402
import check_feature_absence_vocabulary as gate  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"


# ---------------------------------------------------------------------------
# 지면 사본
# ---------------------------------------------------------------------------

def copy_pages(case_dir: Path, dest: Path) -> dict:
    """케이스의 마크다운 파일을 임시 디렉터리에 복사하고 상대 경로별 본문을 반환한다."""
    dest.mkdir(parents=True, exist_ok=True)
    out = {}
    for p in sorted(case_dir.rglob("*.md")):
        rel = p.relative_to(case_dir)
        tgt = dest / rel
        tgt.parent.mkdir(parents=True, exist_ok=True)
        text = p.read_text(encoding="utf-8")
        tgt.write_text(text, encoding="utf-8")
        out[str(rel)] = text
    return out


def write_pages(dest: Path, pages: dict) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    for rel, text in pages.items():
        tgt = dest / rel
        tgt.parent.mkdir(parents=True, exist_ok=True)
        tgt.write_text(text, encoding="utf-8")


def verdict_of(rows: list, name: str):
    for check, _tier, status, detail in rows:
        if check == name:
            return status, detail
    return None, ""


def check_page_boundaries(work: Path, base_pages: dict) -> list:
    """읽지 못한 문서와 코드 예시를 실제 검수 결과에 섞지 않는다."""
    results = []
    dest = work / "read_boundary"
    write_pages(dest, base_pages)
    baseline = gate.check_case(dest)
    unread = dest / "unread.md"
    unread.write_bytes(b"\xff")
    status, _ = verdict_of(gate.check_case(dest), "artifact.pages")
    results.append((status == "FAIL", "UTF8 읽기 실패", "artifact.pages", status))
    unread.write_text("추가 문서", encoding="utf-8")
    original_read = Path.read_text
    def fail_one(path, *args, **kwargs):
        if path == unread:
            raise PermissionError("permission fixture")
        return original_read(path, *args, **kwargs)
    with patch.object(Path, "read_text", fail_one):
        status, _ = verdict_of(gate.check_case(dest), "artifact.pages")
    results.append((status == "FAIL", "읽기 권한 오류", "artifact.pages", status))
    unread.unlink()
    good = gate.check_case(dest) == baseline == gate.check_case(dest)
    results.append((good, "읽기 복구와 반복 동일", "artifact.pages", str(good)))
    heading = str(plan_doc.absence_key_block()["heading"])
    retired = plan_doc.absence_retired()[0]
    for fence in ("```markdown", "~~~markdown"):
        text = (f"{fence}\n# {heading}\n\n| 이름 | 상태 |\n| --- | --- |\n"
                f"| 예시 | {retired} |\n{fence[:3]}\n")
        write_pages(dest, {"example.md": text})
        rows = gate.check_case(dest)
        retired_status, _ = verdict_of(rows, "absence.retired_surface_gone")
        key_status, _ = verdict_of(rows, "absence.reader_key_present")
        good = retired_status == "PASS" and key_status == "FAIL"
        results.append((good, "코드 펜스 안의 표와 제목은 검사 대상에서 제외한다", fence,
                        f"retired={retired_status},key={key_status}"))
    return results


# ---------------------------------------------------------------------------
# 지면 변이 — 산출물이 깨진 상태
# ---------------------------------------------------------------------------

def m_retired_revived(pages: dict) -> str:
    """이전 부재 표기를 셀 전체에 넣은 합성 표를 추가한다."""
    retired = plan_doc.absence_retired()[0]
    rel = sorted(pages)[0]
    pages[rel] += f"\n\n| 항목 | 상태 |\n| --- | --- |\n| 되살린 자리 | {retired} |\n"
    return f"`{retired}` 를 표 칸 전체로 되살림 ({rel})"


def m_key_row_dropped(pages: dict) -> str:
    """부재 표기 설명 표에서 본문에 사용된 축의 행 하나를 제거한다."""
    cols = [str(c).strip() for c in (plan_doc.absence_key_block().get("columns") or [])]
    axes = plan_doc.absence_axes()
    used = set()
    for _rel, text in pages.items():
        for _ln, _h, cells in gate.table_rows(text):
            for c in cells:
                for aid, surf in axes.items():
                    if c == surf or c.startswith(surf + " "):
                        used.add(surf)
    keyed = gate.key_surfaces([(Path(r), t) for r, t in pages.items()], cols)
    target = sorted(used & keyed)[0]
    dropped = 0
    for rel, text in list(pages.items()):
        lines = text.split("\n")
        kill = {ln for ln, header, cells in gate.table_rows(text)
                if header == cols and cells and cells[0] == target}
        if not kill:
            continue
        pages[rel] = "\n".join(l for i, l in enumerate(lines, 1) if i not in kill)
        dropped += len(kill)
    return f"부재 표기 설명 표에서 `{target}` 줄 {dropped}건 제거 (본문은 그대로 그 표기를 쓴다)"


def m_citation_blanked(pages: dict) -> str:
    """인용이 필요한 부재 상태를 포함한 행에서 근거 칸만 비운다."""
    axes = plan_doc.absence_axes()
    surfaces = {v: k for k, v in axes.items()}
    need = plan_doc.absence_citation_required()
    seats = {str(c).strip() for c in (plan_doc.body_citation().get("columns") or [])}
    for rel, text in list(pages.items()):
        for ln, header, cells in gate.table_rows(text):
            hit = any(c == s or c.startswith(s + " ")
                      for c in cells for s, a in surfaces.items() if a in need)
            if not hit:
                continue
            idx = next((i for i, n in enumerate(header) if n in seats and i < len(cells)), None)
            if idx is None or not cells[idx]:
                continue
            lines = text.split("\n")
            parts = lines[ln - 1].split("|")
            # 표 줄은 양끝에 빈 칸이 하나씩 더 생긴다 — 머리글 색인에 1 을 더해 맞춘다.
            parts[idx + 1] = "  "
            lines[ln - 1] = "|".join(parts)
            pages[rel] = "\n".join(lines)
            return f"{rel}:{ln} 의 근거 칸을 비움 (축 표기는 그대로)"
    return ""


def m_key_block_gone(pages: dict) -> str:
    """페이지에서 부재 표기 설명 블록의 제목을 제거한다."""
    heading = str(plan_doc.absence_key_block().get("heading") or "").strip()
    n = 0
    for rel, text in list(pages.items()):
        if heading in text:
            pages[rel] = text.replace(heading, "(제목을 걷어낸 자리)")
            n += 1
    return f"부재 표기 설명 블록 제목 `{heading}` 을 지면 {n}종에서 제거"


PAGE_MUTATIONS = [
    ("물러난 표기 되살림", "absence.retired_surface_gone", m_retired_revived),
    ("부재 표기 설명 표에서 쓰는 축 한 줄 제거", "absence.axis_keyed", m_key_row_dropped),
    ("인용 요구 축의 근거 칸 공란", "absence.cited_axis_grounded", m_citation_blanked),
    ("부재 표기 설명 블록 제목 소멸", "absence.reader_key_present", m_key_block_gone),
]


# ---------------------------------------------------------------------------
# 선언 변이 — 케이스 파일로는 표현할 수 없는 자리
# ---------------------------------------------------------------------------

def d_surface_collision(vocab: dict) -> str:
    """두 축에 같은 표기를 준다 — 독자가 둘을 고를 수 없는 상태."""
    axes = vocab["axes"]
    axes[1]["surface"] = axes[0]["surface"]
    return f"축 {axes[1]['id']} 의 표기를 {axes[0]['id']} 와 같게 함"


def d_retired_emptied(vocab: dict) -> str:
    """물러난 표기 선언을 비운다 — 대조할 대상이 사라진 상태."""
    (vocab.get("retired_surfaces") or {})["surfaces"] = []
    return "retired_surfaces.surfaces 를 비움"


DECL_MUTATIONS = [
    ("두 축이 같은 표기", "absence.axis_surface_distinct", d_surface_collision, "FAIL"),
    ("물러난 표기 선언 소멸", "absence.declared", d_retired_emptied, "SKIP"),
]


def check_prescription_row() -> list:
    """steps/*.yaml 사본에 이전 부재 표기를 권하는 선언을 추가해 FAIL을 확인한다.

    검사 경로를 임시 디렉터리로 바꾼 뒤 호출하고, 종료 시 원래 경로 복원·캐시 초기화·사본 삭제를 수행한다.
    """
    bad = []
    base = gate.retired_prescription_row()
    if base[2] != "PASS":
        return [f"baseline 에서 {base[0]} 가 {base[2]} — 변이 확인 무효"]
    saved = planning_common.AXIS_MAP_PATH
    tmp = Path(tempfile.mkdtemp(prefix="absence_decl_"))
    try:
        src = saved.parent
        for f in sorted(src.glob("*.yaml")):
            shutil.copy2(f, tmp / f.name)
        retired = plan_doc.absence_retired()[0]
        (tmp / "zz_probe.yaml").write_text(
            f"probe_block:\n  replacement: {retired}\n", encoding="utf-8")
        planning_common.AXIS_MAP_PATH = tmp / saved.name
        planning_common.load_axis_map.cache_clear()
        got = gate.retired_prescription_row()
        if got[2] != "FAIL":
            bad.append(f"물러난 표기를 처방하는 선언 자리를 심었는데 판정이 {got[2]} — "
                       f"{got[0]} 는 반증되지 않는다")
    finally:
        planning_common.AXIS_MAP_PATH = saved
        planning_common.load_axis_map.cache_clear()
        shutil.rmtree(tmp, ignore_errors=True)
    return bad


# ---------------------------------------------------------------------------

def pick_case(case_dir: str | None) -> Path:
    if case_dir:
        return Path(case_dir).resolve()
    found = sorted({p.parent for p in CASES_ROOT.rglob("retrieval_log.json")})
    if not found:
        raise SystemExit(f"기준 케이스가 없다: {CASES_ROOT} — 확인할 대상이 0건이다(통과 아님)")
    return found[-1]


def main() -> int:
    ap = argparse.ArgumentParser(description="빈 자리 표기 게이트 반증 하네스")
    ap.add_argument("--case-dir", help="기준 케이스 (생략 시 cases/ 의 마지막 판본)")
    args = ap.parse_args()

    case = pick_case(args.case_dir)
    print(f"=== test_absence_gate v{__version__} ===")
    print(f"기준 케이스 : {case}")

    work = Path(tempfile.mkdtemp(prefix="absence_gate_"))
    try:
        base_dir = work / "baseline"
        base_pages = copy_pages(case, base_dir)
        if not base_pages:
            print(f"지면 0건 — 변이가 성립하지 않는다: {case}")
            return 1

        base_rows = gate.check_case(base_dir)
        decl_row = gate.retired_prescription_row()
        print(f"\n=== baseline (정상 입력) ===")
        ok = True
        for check, tier, status, _d in list(base_rows) + [decl_row]:
            mark = "OK" if status == "PASS" else "BROKEN"
            if status != "PASS":
                ok = False
            print(f"  [{mark}] {check}: {status}")
        if not ok:
            print("\n정상 입력이 전부 PASS 가 아니다. 변이 확인은 무효 — 기준 케이스부터 봐야 한다.")
            return 1

        results = check_page_boundaries(work, base_pages)
        print("\n=== 지면 변이 ===")
        for name, expect, fn in PAGE_MUTATIONS:
            pages = copy.deepcopy(base_pages)
            what = fn(pages)
            changed = pages != base_pages
            d = work / expect.replace(".", "_")
            write_pages(d, pages)
            rows = gate.check_case(d) if changed else []
            status, detail = verdict_of(rows, expect)
            good = changed and status == "FAIL"
            results.append((good, name, expect, status if changed else "무효(변이 미적용)"))
            print(f"  [{'PASS' if good else '실패'}] {name} — {what or '변이 대상 없음'}")
            print(f"        기대 {expect}=FAIL · 실제 {status if changed else '변이 미적용'}")
            if good:
                print(f"        {detail[:150]}")

        print("\n=== 선언 변이 ===")
        for name, expect, fn, want in DECL_MUTATIONS:
            # 캐시를 비우면 다음 로드가 새 객체를 돌려주므로 선언 참조는 회마다 다시 잡는다.
            vocab = planning_common.load_axis_map()["absence_vocabulary"]
            saved = copy.deepcopy(vocab)
            try:
                what = fn(vocab)
                changed = vocab != saved
                rows = gate.check_case(base_dir) if changed else []
                status, detail = verdict_of(rows, expect)
                # `absence.declared`가 SKIP이면 케이스 전체를 PASS로 처리하지 않는지도 검사한다.
                vac = gate.vacuous(rows) if rows else False
                good = changed and status == want and (want != "SKIP" or vac)
                results.append((good, name, expect, status if changed else "무효(변이 미적용)"))
                print(f"  [{'PASS' if good else '실패'}] {name} — {what}")
                print(f"        기대 {expect}={want}"
                      + (" ∧ 케이스가 무검증으로 판정됨" if want == "SKIP" else "")
                      + f" · 실제 {status}" + (f" · 무검증={vac}" if want == "SKIP" else ""))
            finally:
                vocab.clear()
                vocab.update(saved)
                planning_common.load_axis_map.cache_clear()

        print("\n=== 진입점 가드 ===")
        # 읽기 오류는 FAIL, 문서 0건은 SKIP이다. 문서가 없을 때 vacuous가 참인지,
        # 정상 문서가 있는 대조군에서는 거짓인지 함께 검사한다.
        nopages = work / "no_pages"
        nopages.mkdir(parents=True, exist_ok=True)
        guard_rows = gate.check_case(nopages)
        guard_names = [r[0] for r in guard_rows]
        guard_vac = gate.vacuous(guard_rows)
        base_vac = gate.vacuous(base_rows)
        guard_ok = (guard_names == ["artifact.pages"]
                    and guard_rows[0][2] == "SKIP" and guard_vac and not base_vac)
        results.append((guard_ok, "지면 0건인 자리를 통과로 접지 않는다",
                        "artifact.pages",
                        f"판정 {guard_names} · 무검증={guard_vac} · 통제군 무검증={base_vac}"))
        print(f"  [{'PASS' if guard_ok else '실패'}] 지면 0건인 디렉토리를 지목")
        print(f"        기대 artifact.pages=SKIP ∧ 케이스가 무검증으로 판정됨 ∧ "
              f"통제군은 무검증 아님 · 실제 판정 {guard_names} · "
              f"무검증={guard_vac} · 통제군 무검증={base_vac}")

        print("\n=== 선언 트리 변이 ===")
        bad = check_prescription_row()
        results.append((not bad, "물러난 표기를 처방하는 선언 자리",
                        "absence.retired_surface_not_prescribed",
                        "FAIL" if not bad else "; ".join(bad)))
        print(f"  [{'PASS' if not bad else '실패'}] 물러난 표기를 처방하는 선언 자리를 심음")
        for m in bad:
            print(f"        {m}")

        n_bad = sum(1 for good, *_ in results if not good)
        print(f"\n[요약] 판정 행 {len(results)}종 확인 — "
              f"양방향 확인 {len(results) - n_bad}종, 미확인 {n_bad}종")
        if n_bad:
            for good, name, expect, got in results:
                if not good:
                    print(f"  미확인: {expect} ({name}) — 실제 {got}")
            return 1
        print("이 파일의 정상·변형 입력이 기대 판정(PASS·FAIL·SKIP)과 모두 일치합니다.")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
