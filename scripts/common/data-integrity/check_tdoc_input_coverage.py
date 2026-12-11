#!/usr/bin/env python3
"""입력 워크북의 TDoc 번호가 Phase-1 JSON-LD에 포함되는지 검사한다.

입력 파일명·시트명에 따른 파서 선택과 독립적으로, 모든 워크북의 모든 시트에서
첫 행에 `TDoc` 열이 있는 데이터를 모은다. WG별 문서 번호 문법에 맞는 값만
비교하며, 번호가 아닌 값의 제외 건수도 함께 출력한다.

입력 TDoc 집합에서 산출 JSON-LD의 TDoc 집합을 뺀 결과가 누락 후보다. 시트의
정본 여부를 판정하는 검사는 아니므로, 각 후보의 실제 입력 의미는 별도로 확인한다.
알려진 누락은 건수 대신 식별자 집합으로 baseline에 저장한다. 실측 집합이 어느
방향으로든 달라지면 실패한다. 입력을 읽지 못했거나 검사한 입력이 0개인 경우에도
실패하며, `--freeze`는 유효한 현재 측정값만 원자적으로 저장한다.

전체 워크북을 읽으므로 입력 규모에 따라 시간이 걸린다.

사용:
    python3 check_tdoc_input_coverage.py
    python3 check_tdoc_input_coverage.py --freeze
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = next(
    p for p in Path(__file__).resolve().parents if (p / ".git").exists()
)

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_json_atomic  # noqa: E402

#: 이 게이트가 판정하는 TSG. **사유**: Phase 산출이 아직 RAN 에만 놓여 있다.
#: 다른 TSG 의 산출이 놓이면 여기에 이름을 더한다 — WG 목록도 경로도 다시 적지 않는다.
COVERED_TSGS = ("RAN",)
WGS = list(axis.wgs_in(COVERED_TSGS))


def input_meetings(wg):
    return axis.tree_path("ontology_input", wg=wg, doc_type="meetings")


def phase1_instances(wg):
    return axis.tree_path("ontology_instances", wg=wg, phase=1)
BASELINE = PROJECT_ROOT / "docs" / "common" / "baselines" / "tdoc_input_coverage_baseline.json"

WORKBOOK_SUFFIXES = {".xlsx", ".xlsm"}
# 큰 JSON-LD 전체를 메모리에 올리지 않고 줄별로 TDoc 번호를 추출한다.
PRODUCED_RE = re.compile(r'"tdoc:tdocNumber":\s*"([^"]+)"')


def workbook_tdocs(path: Path) -> tuple[set[str], int] | None:
    """워크북의 모든 시트에서 `TDoc` 칼럼 값을 모은다. 열 수 없으면 None."""
    try:
        import openpyxl

        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception:
        return None
    values: set[str] = set()
    sheets = 0
    try:
        for name in workbook.sheetnames:
            rows = workbook[name].iter_rows(values_only=True)
            try:
                header = [str(c).strip() if c is not None else "" for c in next(rows)]
            except StopIteration:
                continue
            col = next(
                (i for i, h in enumerate(header) if h.rstrip("#").strip().lower() == "tdoc"),
                None,
            )
            if col is None:
                continue
            sheets += 1
            values.update(
                str(r[col]).strip()
                for r in rows
                if col < len(r) and r[col] is not None and str(r[col]).strip()
            )
    except Exception:
        return None
    finally:
        workbook.close()
    return values, sheets


def produced(wg: str) -> set[str] | None:
    path = phase1_instances(wg) / "tdocs.jsonld"
    if not path.exists():
        return None
    found: set[str] = set()
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            for match in PRODUCED_RE.finditer(line):
                found.add(match.group(1))
    return found


def per_file_tdocs(wg: str) -> tuple[dict[str, set[str]], list[str], int]:
    """승격 워크북에서 (파일별 TDoc 번호 집합, 읽기 실패 파일, 제외 값 수)를 반환한다.

    TDoc 부재 분류 검사도 이 함수를 호출해 같은 워크북 읽기·번호 규칙을 사용한다.
    """
    # TDoc 접두는 이름을 잘라 짓지 않는다 — 레지스트리가 데이터로 들고 있다.
    # `R{wg[3:]}-` 는 RAN 다섯에서만 우연히 맞고 이름이 세 글자인 파티션에서는 `^R-` 가 되어
    # 어떤 TDoc 도 매치하지 않는다. 계수가 0 이 되고 리포트는 초록으로 남는다.
    grammar = axis.tdoc_pattern(wg)
    input_dir = input_meetings(wg) / "TDoc_List"
    per_file: dict[str, set[str]] = {}
    unreadable: list[str] = []
    non_tdoc = 0
    if not input_dir.is_dir():
        return per_file, unreadable, non_tdoc
    for path in sorted(p for p in input_dir.iterdir() if p.suffix.lower() in WORKBOOK_SUFFIXES):
        result = workbook_tdocs(path)
        if result is None:
            unreadable.append(path.name)
            continue
        raw, _ = result
        kept = {v for v in raw if grammar.match(v)}
        non_tdoc += len(raw) - len(kept)
        if kept:
            per_file[path.name] = kept
    return per_file, unreadable, non_tdoc


def scan(wg: str) -> dict:
    input_dir = input_meetings(wg) / "TDoc_List"
    out = produced(wg)
    if out is None or not input_dir.is_dir():
        return {"absent": [], "owners": {}, "unreadable": [], "non_tdoc": 0, "ready": False}

    per_file, unreadable, non_tdoc = per_file_tdocs(wg)

    union: set[str] = set().union(*per_file.values()) if per_file else set()
    absent = union - out
    owners = Counter()
    for name, values in per_file.items():
        hit = len(values & absent)
        if hit:
            owners[name] = hit
    return {
        "absent": sorted(absent),
        "owners": dict(owners.most_common()),
        "unreadable": unreadable,
        "non_tdoc": non_tdoc,
        "union": len(union),
        "produced": len(out),
        "ready": True,
    }


def read_identity_baseline(path: Path, field: str, *, wgs, classes=None,
                           require_all_wgs: bool = False) -> dict:
    """두 TDoc 부재 검사가 쓰는 신원 집합의 구조·중복·검사 범위를 확인한다."""
    def unique_object(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"baseline 중복 키: {key}")
            out[key] = value
        return out

    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(data, dict) or not isinstance(data.get(field), dict):
        raise ValueError(f"baseline {field}는 WG별 객체여야 한다")
    known = data[field]
    if set(known) - set(wgs) or (require_all_wgs and set(known) != set(wgs)):
        raise ValueError("baseline WG 집합이 검사 범위와 다르다")
    for wg, value in known.items():
        if classes is None:
            groups = {field: value}
        else:
            if not isinstance(value, dict) or set(value) - set(classes):
                raise ValueError(f"baseline 결함 부류가 올바르지 않다: {wg}")
            groups = value
        for name, identities in groups.items():
            if not isinstance(identities, list) or any(
                    not isinstance(item, str) or not item.strip() for item in identities):
                raise ValueError(f"baseline 신원은 문자열 배열이어야 한다: {wg}/{name}")
            if len(set(identities)) != len(identities):
                raise ValueError(f"baseline 신원이 중복된다: {wg}/{name}")
    return known


def _run(freeze: bool) -> int:
    observed: dict[str, list[str]] = {}
    skipped_wgs: list[str] = []
    unreadable_inputs = []
    observed_inputs = 0
    for wg in WGS:
        report = scan(wg)
        if not report["ready"]:
            skipped_wgs.append(wg)
            print(f"[{wg}] 입력 또는 산출이 없어 판정 대상 아님")
            continue
        if report["absent"]:
            observed[wg] = report["absent"]
        observed_inputs += report["union"]
        print(
            f"[{wg}] 입력 합집합 {report['union']:,} · 산출 {report['produced']:,} · "
            f"산출에 없음 {len(report['absent']):,} · TDoc 문법 밖 값 {report['non_tdoc']:,}"
        )
        for name, hit in report["owners"].items():
            print(f"   부재 {hit:,}건의 출처: {name}")
        for name in report["unreadable"]:
            print(f"   🔴 열 수 없는 워크북: {name}")
            unreadable_inputs.append(f'{wg}/{name}')

    if unreadable_inputs:
        print(f'\n🔴 워크북 {len(unreadable_inputs)}개를 읽지 못해 전체 커버리지를 판정할 수 없다')
        return 1
    if not observed_inputs:
        print("\n🔴 검사한 입력 TDoc 신원이 0건입니다. 수집·입력 승격을 확인하십시오.")
        return 1
    if freeze:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(BASELINE, {"absent": observed})
        print(
            f"\n동결: {BASELINE.relative_to(PROJECT_ROOT)} — "
            f"부재 {sum(len(v) for v in observed.values()):,}건"
        )
        return 0

    if not BASELINE.exists():
        print(f"\n🔴 baseline이 없습니다: {BASELINE.relative_to(PROJECT_ROOT)} — 측정값을 검토한 뒤 --freeze로 저장하십시오")
        return 1

    base = read_identity_baseline(BASELINE, "absent", wgs=WGS)
    drift = 0
    for wg in sorted(set(base) | set(observed)):
        before, now = set(base.get(wg, [])), set(observed.get(wg, []))
        added, gone = sorted(now - before), sorted(before - now)
        if added:
            print(
                f"🔴 [{wg}] baseline 에 없던 부재 {len(added)}: {', '.join(added[:5])}"
                + (" …" if len(added) > 5 else "")
            )
            drift += 1
        if gone:
            print(
                f"🔴 [{wg}] baseline 에 있던 부재가 사라짐 {len(gone)}: {', '.join(gone[:5])}"
                + (" …" if len(gone) > 5 else "")
                + " — 누락을 보완했다면 결과를 검토한 뒤 --freeze로 저장하십시오"
            )
            drift += 1

    if drift:
        print(f"\n🔴 baseline 대비 식별자 집합 변경 {drift}건")
        return 1

    print(
        f"\n✅ 검사한 입력 중 산출에 없는 TDoc {sum(len(v) for v in observed.values()):,}건의 식별자 집합이 baseline과 같습니다"
        + (f" (판정 대상 아님: {', '.join(skipped_wgs)})" if skipped_wgs else "")
    )
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true", help="현 실측을 baseline 으로 동결")
    args = ap.parse_args()
    try:
        return _run(args.freeze)
    except (OSError, UnicodeError, ValueError, RuntimeError) as exc:
        print(f"🔴 검사 또는 baseline 저장 실패: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
