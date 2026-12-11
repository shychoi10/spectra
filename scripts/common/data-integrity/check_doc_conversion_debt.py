#!/usr/bin/env python3
"""derived 경로의 워드 문서 후보를 이름·머리 표지·원장 경로로 분류한다.

`axis` 가 정한 코퍼스 아래에서 경로에 `derived` 가 있는 `.doc` 와
`.docx`/`.docm` 파일·심링크를 훑는다. `(파티션, 레이어)` 별 사용 코드 판정은
`CONSUMED` 선언을 따른다. 이 검사는 실제 파서나 변환기를 실행하지 않는다.

`converted` 는 `.doc` 곁의 두 후보 이름 중 하나가 존재하고, 읽은 입력 머리
16바이트에 NASCA·TSD 표지가 없으면 후보를 계수에서 제외한다. 형제의 유형·크기·
본문은 검증하지 않는다. `ooxml_readable` 은 입력 또는 `입력 이름+.docx` 형제의
`PK` 머리를 확인한다. `PK` 는 유효한 ZIP·OOXML이나 본문 파싱 성공의 증명이
아니며, NASCA·TSD 이름 바이트도 DRM 원인이나 변환 불가능성의 증명이 아니다.
두 함수는 입력 머리를 읽지 못하면 제외하지 않고 기존 경로·원장 분류로 넘긴다.

제외되지 않은 후보를 원장(`unconvertible_doc.tsv`)의 경로와 대조한다. 원장의
증상·원인 열은 검증하지 않으며, 경로가 있다는 것은 현재 바이트를 설명했거나
변환 불가능함을 증명했다는 뜻이 아니다. 같은 합계여도 원장 밖의 새 경로는
미설명으로 남는다. 0바이트와 프로젝트 안의 `source` 경로를 보는 심링크는
별도 계수다. `source` 라는 경로 요소는 실제 원본성·생산 이력의 증명이 아니다.

기본 측정은 무대상, 제외되지 않은 미선언 자리, 다른 곳을 보거나 끊긴 링크,
사용 코드 선언이 True 인 자리의 미설명 후보, 원장에서 다시 만나지 못한 경로를
차단한다. 제외된 후보는 미선언 자리·링크 검사를 거치지 않는다. 원장의 stale
판정도 변환·삭제의 원인을 확정하지 않는다.

차단 사유가 없으면 사용 코드 선언이 True 인 자리만 baseline 과 대조한다. baseline
자동 갱신은 없고 `--freeze` 로 의도해서 쓴다 (CLAUDE.md §5.2). `--list` 는
`collect` 의 경로 목록을 출력하고 바로 종료하므로 기본 측정의 차단 검사를
실행하지 않는다. 무대상·0바이트·원장 분류 기준도 목록과 기본 측정에서 다르다.

Usage:
    python3 check_doc_conversion_debt.py
    python3 check_doc_conversion_debt.py --freeze
    python3 check_doc_conversion_debt.py --list RAN/formal
    python3 check_doc_conversion_debt.py --list RAN/formal --unexplained

반증 시험: `test_doc_conversion_debt_gate.py` (합성 이름·머리·경로 표지).
LLM 호출: 0건. 실제 코퍼스의 수치·파서 성공·손상 원인은 이 설명에서 주장하지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from atomic_io import write_json_atomic  # noqa: E402
#: 걷기 시작점 — 그 아래 첫 칸이 파티션이다(저장 자리 `data/corpus` 와 다르다).
#: 선언은 `axis.TREE_LAYOUT` 한 곳에만 있고 여기서 다시 적지 않는다.
CORPUS = axis.tree_root("corpus", root=PROJECT_ROOT)
BASELINE = PROJECT_ROOT / "docs" / "common" / "baselines" / "doc_conversion_debt_baseline.json"

# 자리 -> 그 자리의 문서 본문을 여는 사용 코드가 있는가.
#
# 🔴 키는 레이어가 아니라 **파티션과 레이어의 쌍**이다. 사용 코드는 파티션마다 따로
# 생기므로 `formal` 하나로 키를 잡으면, 먼저 온 파티션이 적어 둔 판정 위에 뒤에 오는
# 파티션이 말없이 올라탄다 — 판정을 받은 적이 없는 자리가 판정을 물려받고, 아직
# 변환 단계를 돌리지 않은 남의 트랙 반입분이 이 게이트의 미설명 부채로 잡힌다.
# 어느 파티션도 무표기 기본값 자리를 차지하지 않는다 (CLAUDE.md §5.3).
#
# 제외되지 않은 새 자리의 후보는 판정을 적기 전까지 통과하지 못한다.
CONSUMED = {
    # phase-1 파서가 이 자리의 `.docx` 본문을 연다.
    "RAN/formal": True,
    # 이 자리에는 본문 사용 코드가 없다고 선언한다. 모든 파일이 심링크라는 뜻은 아니다.
    "RAN/email": False,
}

# 원장의 경로 집합과 후보 경로를 대조한다. 원인 설명의 정확성·현재 바이트 신원이나
# 남은 작업의 완료 여부는 이 집합 대조로 검증하지 않는다.
#
# 두 부류를 하나의 수로 합쳐 동결하면 게이트가 아무 말도 하지 못한다 — 원장의
# 한 건이 나중에 변환되고 그 자리에 새 결함이 하나 생기면 수는 그대로이고 게이트는
# 통과한다. 그래서 계수가 아니라 **경로**로 가른다. 사용 코드가 있는 레이어의 불변식은
# "동결된 수와 같다"가 아니라 "설명되지 않은 미변환이 없다"이다.
LEDGER = (PROJECT_ROOT / "logs" / "common" / "data-axis-restructure"
          / "unconvertible_doc.tsv")


def load_ledger() -> set[str]:
    """원장에 적힌 미변환 경로 (리포 루트 기준 상대)."""
    if not LEDGER.exists():
        return set()
    out = set()
    for i, line in enumerate(LEDGER.read_text(encoding="utf-8").splitlines()):
        if i == 0 or not line.strip():
            continue          # 머리글
        cols = line.split("\t")
        if len(cols) >= 3 and cols[2].strip():
            out.add(cols[2].strip().replace("\\", "/"))
    return out


def converted(doc: Path) -> bool:
    """형제 이름 존재·입력 머리 표지에 따른 계수 제외 여부.

    `X.docx` 또는 `X.doc.docx` 가 존재하는지 본다. 형제의 파일 유형·본문·ZIP
    유효성은 확인하지 않는다. 입력의 머리 16바이트에 NASCA·TSD 표지가 있으면
    제외하지 않으며, 입력 머리 읽기 실패도 False 다. 반환값은 변환 성공의 증명이 아니다.
    """
    if not (doc.with_suffix(".docx").exists() or Path(str(doc) + ".docx").exists()):
        return False
    try:
        with doc.open("rb") as fh:
            head = fh.read(16)
    except OSError:
        # 형제 이름의 존재만으로 읽지 못한 입력을 계수에서 빼지 않는다.
        return False
    return not (b"NASCA" in head or head.startswith(b"%TSD-"))


#: 두 바이트 머리 표지만 대조한다. ZIP 구조나 실제 파서 실행은 검증하지 않는다.
ZIP_HEAD = b"PK"


def _head(p: Path, n: int) -> bytes | None:
    try:
        with p.open("rb") as fh:
            return fh.read(n)
    except OSError:
        return None


def ooxml_readable(doc: Path) -> bool:
    """입력 또는 덧붙인 `.docx` 형제의 `PK` 머리에 따른 계수 제외 여부.

    입력 머리 읽기 실패와 입력의 NASCA·TSD 표지는 False 다. 그 외에는
    입력 또는 형제의 `PK` 두 바이트를 본다. 실제 ZIP·OOXML 유효성, 변환 이력이나
    파서 성공을 확인하지 않는다.
    """
    head = _head(doc, 16)
    if head is None:
        # 입력을 확인하지 못하면 형제 머리만으로 제외하지 않는다.
        return False
    if head.startswith(ZIP_HEAD):
        return True
    if b"NASCA" in head or head.startswith(b"%TSD-"):
        return False
    return _head(Path(str(doc) + ".docx"), 2) == ZIP_HEAD


def _layer(doc: Path) -> str:
    try:
        return "/".join(doc.relative_to(CORPUS).parts[:2])
    except ValueError:
        return "?"


def scan():
    """derived 경로 후보를 훑어 (경로, 확장자 부류, 자리, 계수에서 제외하는가) 를 낸다.

    부류는 "doc" · "ooxml". `measure` 와 `collect` 가 같은 술어를 쓰도록 한 자리에 둔다.
    """
    def fail(error):
        raise error

    for directory, dirs, files in os.walk(CORPUS, onerror=fail):
        dirs.sort()
        # 디렉토리를 보는 심링크도 기존 링크 분류에 남기되 그 안으로 걷지는 않는다.
        links = [name for name in dirs if (Path(directory) / name).is_symlink()]
        for name in sorted(files + links):
            doc = Path(directory) / name
            suffix = doc.suffix.lower()
            if suffix not in {".doc", ".docx", ".docm"}:
                continue
            kind = "doc" if suffix == ".doc" else "ooxml"
            # 끊긴 심링크는 `is_file()` 이 False 다. 그것만 보고 거르면 깨진 링크가
            # 훑기 전에 빠져 "그런 자리는 없다"와 구별되지 않는다. 이름이 `.doc` 인
            # 디렉토리(중첩 ZIP 이 만든다)는 문서가 아니므로 여기서 빠진다.
            if "derived" not in doc.relative_to(CORPUS).parts or not (doc.is_file() or doc.is_symlink()):
                continue
            layer = _layer(doc)
            if kind == "doc":
                yield doc, kind, layer, converted(doc)
            elif CONSUMED.get(layer) is False:
                # 본문을 여는 쪽이 없는 자리 — 훑은 수에는 넣되 머리는 읽지 않는다.
                yield doc, kind, layer, True
            else:
                # 끊긴 링크 · 0바이트는 읽히지 않는 쪽으로 넘겨 아래 분류가 가른다.
                ok = doc.exists() and doc.stat().st_size > 0 and ooxml_readable(doc)
                yield doc, kind, layer, ok


def link_target(doc: Path) -> str | None:
    """심링크 목적지를 프로젝트 내부의 `source` 경로 요소 유무로 분류한다.

    심링크가 아니면 None, resolve 의 OSError·순환 오류는 dangling, 루트 밖은 outside 다. 루트 안의
    `source` 요소는 source, 나머지는 other 다. 실제 슬롯 문법·원본 신원은 검증하지 않는다.
    """
    if not doc.is_symlink():
        return None
    try:
        target = doc.resolve(strict=True)
    except (OSError, RuntimeError):
        return "dangling"
    try:
        return "source" if "source" in target.relative_to(PROJECT_ROOT).parts else "other"
    except ValueError:
        return "outside"


def measure() -> dict:
    """자리별 후보 분류. 제외되지 않은 미선언 자리는 `unknown` 으로 모은다.

    `pending` 은 `explained + unexplained` 로 항상 쪼개 둔다 — 사용 코드가 있는
    레이어에서 뒤의 것이 곧 지금 봐야 할 일이다.
    """
    ledger = load_ledger()
    acc = {k: {"pending": 0, "explained": 0, "unexplained": 0,
               "zero_byte": 0, "linked": 0} for k in CONSUMED}
    unknown: dict[str, int] = {}
    odd_links: list[str] = []
    seen_in_ledger: set[str] = set()
    scanned = {"doc": 0, "ooxml": 0}

    for doc, kind, layer, ok in scan():
        scanned[kind] += 1
        if ok:
            continue
        if layer not in CONSUMED:
            unknown[layer] = unknown.get(layer, 0) + 1
            continue
        rel = str(doc.relative_to(PROJECT_ROOT)).replace("\\", "/")
        link = link_target(doc)
        if link == "source":
            acc[layer]["linked"] += 1
            continue
        if link is not None:
            odd_links.append(f"{rel}  (→{link})")
            continue
        if rel in ledger:
            seen_in_ledger.add(rel)
        if doc.stat().st_size == 0:
            acc[layer]["zero_byte"] += 1
            continue
        acc[layer]["pending"] += 1
        acc[layer]["explained" if rel in ledger else "unexplained"] += 1

    # 원장에 있으나 이번 후보 대조에서 만나지 못한 경로. 제외·누락의 원인을 확정하지 않는다.
    return {"scanned": scanned, "layers": acc, "unknown": unknown,
            "odd_links": sorted(odd_links),
            "ledger_stale": sorted(ledger - seen_in_ledger)}


def collect(layer: str, unexplained_only: bool = False) -> list[str]:
    ledger = load_ledger() if unexplained_only else set()
    out = []
    for doc, _kind, cell, ok in scan():
        if ok:
            continue
        if cell == layer:
            if link_target(doc) == "source":
                continue
            rel = str(doc.relative_to(PROJECT_ROOT)).replace("\\", "/")
            if unexplained_only and rel in ledger:
                continue
            out.append(rel)
    return sorted(out)


def _main() -> int:
    ap = argparse.ArgumentParser(description="derived 슬롯에서 파서가 읽지 못하는 워드 문서 계수")
    ap.add_argument("--freeze", action="store_true", help="현재 측정치를 baseline 으로 동결")
    # 자리 이름은 `CONSUMED` 의 키만 받는다. 아무 문자열이나 받으면 오타 난 자리도
    # 빈 목록을 돌려주어 "미변환 0건"과 구별되지 않는다.
    ap.add_argument("--list", metavar="CELL", choices=sorted(CONSUMED),
                    help="해당 자리(파티션/레이어)의 미변환 목록 출력: " + ", ".join(sorted(CONSUMED)))
    ap.add_argument("--unexplained", action="store_true",
                    help="--list 와 함께: 원장에 없는 것만 (지금 봐야 할 일)")
    args = ap.parse_args()

    if args.list:
        for p in collect(args.list, args.unexplained):
            print(p)
        return 0

    m = measure()

    if sum(m["scanned"].values()) == 0:
        print("🔴 derived 슬롯에서 워드 문서를 하나도 훑지 못했다 — 경로가 어긋났는지 볼 것")
        return 1

    print(f"[측정] derived 슬롯 `.doc` {m['scanned']['doc']:,}건 · "
          f"`.docx`/`.docm` {m['scanned']['ooxml']:,}건")
    for layer, cnt in sorted(m["layers"].items()):
        tag = "읽는 소비자 있음" if CONSUMED[layer] else "읽는 소비자 없음"
        print(f"  {layer:12s} ({tag}): 미변환 {cnt['pending']:,} "
              f"(원장 {cnt['explained']:,} · 미설명 {cnt['unexplained']:,}) "
              f"· 0바이트 {cnt['zero_byte']:,} · 원본 링크 {cnt['linked']:,}")

    if m["unknown"]:
        print("\n🔴 소비자 판정이 없는 레이어 — CONSUMED 에 적기 전까지 통과시키지 않는다")
        for layer, n in sorted(m["unknown"].items()):
            print(f"    {layer}: 미변환 {n:,}")
        return 1

    if m["odd_links"]:
        print(f"\n🔴 어디를 보는지 모르는 심링크 {len(m['odd_links']):,}건 — "
              f"원본 슬롯을 보면 부채가 아니고, 그 밖을 보면 무엇인지 정해야 한다")
        for line in m["odd_links"][:10]:
            print(f"    {line}")
        if len(m["odd_links"]) > 10:
            print(f"    … 외 {len(m['odd_links']) - 10:,}건")
        return 1

    # 사용 코드가 있는 레이어의 불변식: 설명되지 않은 미변환이 없다.
    # 이 검사는 baseline 보다 앞선다 — 동결로 덮을 수 있는 종류의 사실이 아니다.
    blocked = False
    for layer, cnt in sorted(m["layers"].items()):
        if CONSUMED[layer] and cnt["unexplained"]:
            blocked = True
            print(f"\n🔴 {layer}: 설명되지 않은 미변환 {cnt['unexplained']:,}건 — "
                  f"이 자리의 문서 본문을 여는 소비자가 있다")
            print(f"    변환하거나, 변환되지 않는 이유를 "
                  f"{LEDGER.relative_to(PROJECT_ROOT)} 에 적을 것")
            print(f"    목록: --list {layer} --unexplained")

    if m["ledger_stale"]:
        blocked = True
        print(f"\n🔴 원장에 적혔으나 더는 미변환이 아닌 항목 {len(m['ledger_stale'])}건 — "
              f"변환됐거나 사라졌다")
        for rel in m["ledger_stale"][:10]:
            print(f"    {rel}")
        if len(m["ledger_stale"]) > 10:
            print(f"    … 외 {len(m['ledger_stale']) - 10}건")
        print(f"    원장에서 뺄 것 ({LEDGER.relative_to(PROJECT_ROOT)}) — "
              f"참이 아닌 기록은 다음 결함을 가린다")

    if blocked:
        return 1

    # 얼리는 것은 **사용 코드가 있는 자리**뿐이다. 사용 코드가 없는 자리의 수는 부채가
    # 아니라 그 트랙의 반입 진행량이므로, 얼리면 형제 트랙이 한 벌 더 받을 때마다
    # 이 게이트가 그것을 내 회귀로 보고한다 — 기준선이 결함이 아니라 코퍼스 부피를
    # 쫓게 된다. 그 자리들은 위의 [측정] 줄로 계속 보이되 대조하지 않는다.
    watched = {k: v for k, v in m["layers"].items() if CONSUMED[k]}

    if args.freeze:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(BASELINE, watched)
        print(f"\n동결 → {BASELINE.relative_to(PROJECT_ROOT)}")
        return 0

    if not BASELINE.exists():
        print(f"\n🔴 baseline 없음: {BASELINE.relative_to(PROJECT_ROOT)} — --freeze 로 의도해서 만들 것")
        return 1

    frozen = json.loads(BASELINE.read_text(encoding="utf-8"))
    if not isinstance(frozen, dict) or any(
        not isinstance(counts, dict) or any(type(n) is not int or n < 0 for n in counts.values())
        for counts in frozen.values()
    ):
        raise ValueError("baseline must map layers to nonnegative integer counts")
    drift = [(k, frozen.get(k), watched.get(k))
             for k in sorted(set(frozen) | set(watched))
             if frozen.get(k) != watched.get(k)]

    if drift:
        print(f"\n[대조] 어긋남 {len(drift)}건")
        for k, a, b in drift:
            print(f"  🔴 {k}\n       baseline: {a}\n       실측:     {b}")
        print("\n어긋남은 방향과 무관하게 차단한다. 의도한 변화면 --freeze 로 갱신하고 "
              "무엇이 왜 바뀌었는지 함께 기록할 것 (CLAUDE.md §5.2).")
        return 1

    print("\n[PASS] 미변환 계수 baseline 일치")
    return 0


def main() -> int:
    try:
        return _main()
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"[FAIL] document conversion measurement: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
