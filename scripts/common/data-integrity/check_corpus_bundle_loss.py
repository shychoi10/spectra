#!/usr/bin/env python3
"""check_corpus_bundle_loss.py — 파서의 입력 선택에서 제외되는 코퍼스 문서를 센다.

측정 범위
---------
TDoc 폴더에는 본문·표지·초안 CR·부속서·비교본이 함께 들어올 수 있다.
현재 TDoc 파서는 `tdoc_documents`가 선택한 본문 한 개와 표지를 읽는다.
이 검사는 나머지 문서 수와 해당 폴더를 기록한다. 선택되지 않은 문서가 있는
폴더와, 파서가 문서를 하나도 선택하지 못한 폴더는 구분해서 집계한다.
파서의 문서 선택 범위를 바꾸려면 `tdoc_documents`를 수정해야 한다.

문서 선택 규칙은 실제 파서 모듈에서 가져온다.
- meetings: WG별 `parse_tdoc_lib.tdoc_documents`가 선택한 문서 수를 사용한다.
- change-requests: 공통 `cr_inputs.collect`가 모은 경로 집합을 사용한다.
  이 함수는 CR 팩의 하위 폴더도 탐색한다.
해당 파서 모듈이 없으면 그 분기의 문서는 선택되지 않은 것으로 센다.

변환본 `X.docx.docx`가 있는 원본 `X.docx`는 중복 집계에서 제외한다.
파서의 `drop_shipped_twins`로 동일 문서의 배포 형식 쌍도 정리한다.
본문 또는 앞선 표지와 바이트가 같아 파서가 제외한 표지 사본은 도달 불가
문서 수에 포함된다. 따라서 이 수치는 서로 다른 내용의 누락 건수와는 다르다.

기준값 대조
-----------
수치와 손실 폴더 경로 집합의 해시를 다음 로컬 기준 파일에 저장한다.
`docs/common/baselines/corpus_bundle_loss_baseline.json`
건수가 같아도 누락된 폴더가 바뀌면 해시가 달라진다. 일반 검사는 증가·감소를
모두 불일치로 처리한다. 의도한 변경을 확인한 뒤 `--freeze`로 갱신한다.
읽을 수 없는 문서 링크는 기준값으로 허용하지 않으며 대조·저장 전에 실패한다.
특정 분기의 손실 폴더 목록은 `--list BRANCH`로 확인한다.

사용:
    python3 check_corpus_bundle_loss.py            # 측정 및 기준값 대조
    python3 check_corpus_bundle_loss.py --freeze   # 확인한 현재 측정치를 기준값으로 저장

Spec: docs/common/standards/ — data-integrity 정책 참조.
LLM 호출: 0건. 로컬 파일과 파서의 문서 선택 결과를 집계한다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import types
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from atomic_io import write_json_atomic  # noqa: E402
#: 걷기 시작점 — 그 아래 첫 칸이 파티션이다(저장 자리 `data/corpus` 와 다르다).
#: 선언은 `axis.TREE_LAYOUT` 한 곳에만 있고 여기서 다시 적지 않는다.
CORPUS = axis.tree_root("corpus", root=PROJECT_ROOT)
BASELINE = PROJECT_ROOT / "docs" / "common" / "baselines" / "corpus_bundle_loss_baseline.json"
#: 파서는 이 검사기와 같은 저장소의 것을 쓴다. 재는 코퍼스의 뿌리(`PROJECT_ROOT`)를 옮겨도 따라가지 않는다.
PARSER_ROOT = PROJECT_ROOT

DOC_SUFFIXES = {".docx", ".docm"}


def _readable(f: Path) -> bool:
    return f.is_file() and f.suffix.lower() in DOC_SUFFIXES


def _broken(f: Path) -> bool:
    """문서 확장자를 가진 링크가 실제 파일로 연결되지 않는지 확인한다.

    끊긴 링크는 `is_file()`만으로 제외하면 측정에서 사라지므로 별도로 센다.
    """
    return (f.is_symlink() and not f.is_file()
            and f.suffix.lower() in DOC_SUFFIXES)


def _converted_original(f: Path) -> bool:
    """phase-0 변환본 `X.docx.docx` 가 곁에 있는 원본 `X.docx`. 같은 문서를 두 번 세지 않는다."""
    return (f.parent / (f.name + ".docx")).is_file()


def _editions(tsg: str):
    """한 문서를 두 형식에 담은 배포 쌍(`X.docx` · 변환본 `X.doc.docx`)에서 파서가 고르지 않는 판을 빼는 함수.

    배포된 `docx_pick.drop_shipped_twins` 를 그대로 쓴다. 모듈이 없으면 아무것도 빼지 않는다.

    > 주의: 파서는 쌍에서 글이 많은 판 하나만 읽는다(`tdoc_documents` · `cr_inputs.collect`). 빼지 않으면 같은 문서의
    > 다른 판이 「못 읽는 문서」로 세어진다. `X.docx.docx` 곁의 원본 `X.docx` 를 한 번만 세는 것(`_converted_original`)과
    > 같은 원리다. 규칙을 여기에 다시 적으면 파서와 갈라지므로 파서가 쓰는 함수를 불러 쓴다.
    """
    try:
        live = axis.tree_path("scripts", tsg=tsg, wg="common", root=PARSER_ROOT)
    except (KeyError, ValueError):
        return lambda docs: docs
    src = live / "docx_pick.py"
    if not src.is_file():
        return lambda docs: docs
    mod = types.ModuleType(f"docx_pick_{tsg}")
    mod.__file__ = str(src)
    sys.modules[mod.__name__] = mod
    exec(compile(src.read_text(encoding="utf-8"), str(src), "exec"), mod.__dict__)
    return mod.drop_shipped_twins


def _picker(tsg: str, wg: str):
    """폴더에서 그 WG 의 배포된 TDoc 파서가 읽는 문서 수(`tdoc_documents` 묶음의 길이)를 세는 함수. 파서가 없으면 None.

    모듈 파일을 실행해 불러오되 `__file__` 은 배포 자리로 둔다 — 파서가 제 자리에서
    저장소 뿌리를 찾기 때문이다.
    """
    try:
        live = axis.tree_path("scripts", tsg=tsg, wg=wg, phase=6, root=PARSER_ROOT) / "tdoc-parser"
    except (KeyError, ValueError):
        return None
    src = live / "parse_tdoc_lib.py"
    if not src.is_file():
        return None
    mod = types.ModuleType(f"parse_tdoc_lib_{wg}")
    mod.__file__ = str(src)
    sys.modules[mod.__name__] = mod  # dataclass 가 제 모듈을 sys.modules 에서 찾는다
    sys.path.insert(0, str(live))
    try:
        exec(compile(src.read_text(encoding="utf-8"), str(src), "exec"), mod.__dict__)
    finally:
        sys.path.remove(str(live))
    return lambda folder: len(mod.tdoc_documents(folder))


def _cr_reached(tsg: str, derived: Path):
    """한 WG CR 슬롯에서 배포된 `cr_inputs.collect` 가 모으는 문서 경로 집합. 모듈이 없으면 None.

    > 주의: 이 게이트는 팩 안 하위 폴더 문서를 「재귀하지 않으므로 도달 불가」로 흉내냈다. 그런데 CR 파서는
    > `rglob` 으로 하위 폴더까지 읽는다. 안쪽 zip 을 푸는 추출기 수리 뒤 RAN5 한 분기에서만 읽는 문서
    > 4,714 건이 손실로 잘못 세어졌다(`RP-180090/R5-181032/…`). 규칙을 흉내내면 파서와 갈라진다.
    """
    try:
        live = axis.tree_path("scripts", tsg=tsg, wg="common", root=PARSER_ROOT)
    except (KeyError, ValueError):
        return None
    src = live / "cr_inputs.py"
    if not src.is_file():
        return None
    mod = types.ModuleType(f"cr_inputs_{tsg}")
    mod.__file__ = str(src)
    sys.modules[mod.__name__] = mod
    sys.path.insert(0, str(live))
    try:
        exec(compile(src.read_text(encoding="utf-8"), str(src), "exec"), mod.__dict__)
    finally:
        sys.path.remove(str(live))
    files, _unreadable = mod.collect(derived)
    return {f for f, _release in files}


def _split(folder: Path, editions=None) -> tuple[list[Path], list[Path], int]:
    """(폴더 직속 문서, 하위 폴더 문서, 깨진 링크 수). `editions` 가 있으면 그것이 남긴 판만 센다(`_editions`)."""
    top, nested, broken = [], [], 0
    for child in folder.iterdir():
        if _broken(child):
            broken += 1
        elif child.is_file():
            if child.suffix.lower() in DOC_SUFFIXES and not _converted_original(child):
                top.append(child)
        elif child.is_dir() and not child.is_symlink():
            def walk_error(error: OSError) -> None:
                raise error
            for base, directories, files in os.walk(child, onerror=walk_error):
                for name in directories + files:
                    f = Path(base) / name
                    if _broken(f):
                        broken += 1
                    elif _readable(f) and not _converted_original(f):
                        nested.append(f)
                directories[:] = sorted(name for name in directories
                                        if not (Path(base) / name).is_symlink())
    if editions is not None:
        keep = set(editions(top + nested))
        top, nested = [f for f in top if f in keep], [f for f in nested if f in keep]
    return top, nested, broken


def _tally(folder: Path, acc: dict, pick=None, reached=None, editions=None) -> None:
    """`reached`(경로 집합)가 있으면 그 안의 문서만 도달 가능, 아니면 `pick(folder)` 가 센 묶음 문서만."""
    top, nested, broken = _split(folder, editions)
    acc["broken_links"] += broken
    if broken:
        acc["_broken"].append(str(folder.relative_to(PROJECT_ROOT)).replace("\\", "/"))
    if not top and not nested:
        return
    acc["folders"] += 1
    if reached is not None:
        reachable = sum(1 for f in top + nested if f in reached)
    else:
        reachable = pick(folder) if pick is not None else 0
    if type(reachable) is not int or not 0 <= reachable <= len(top) + len(nested):
        raise ValueError(f"{folder}: 파서의 도달 문서 수가 문서 집합 범위를 벗어남: {reachable!r}")
    unreachable = len(top) + len(nested) - reachable
    acc["documents"] += len(top) + len(nested)
    acc["unreachable"] += unreachable
    if unreachable:
        acc["folders_with_loss"] += 1
        acc["_loss"].append(str(folder.relative_to(PROJECT_ROOT)).replace("\\", "/"))
    if reachable == 0:
        acc["folders_fully_invisible"] += 1


def _new() -> dict:
    return {"folders": 0, "documents": 0, "unreachable": 0,
            "folders_with_loss": 0, "folders_fully_invisible": 0,
            "broken_links": 0, "_loss": [], "_broken": []}


# 기준 파일 크기를 제한하면서 폴더 집합의 변경도 감지하도록 정렬된 경로의
# 해시를 저장한다. 해시만으로 변경 경로를 알 수는 없으므로 실제 경로는
# `--list`로 별도 조회한다.
def _digest(loss_paths: list[str]) -> str:
    h = hashlib.sha256("\n".join(sorted(loss_paths)).encode("utf-8"))
    return h.hexdigest()[:16]


def _seal(acc: dict) -> dict:
    """기준값 대조에 쓸 집계 수치와 손실 폴더 집합의 해시를 반환한다."""
    out = {k: v for k, v in acc.items() if not k.startswith("_")}
    out["loss_digest"] = _digest(acc["_loss"])
    return out


def measure() -> dict:
    """분기별 손실 계수. 키 = `{TSG}/{doctype}/{WG}`."""
    out: dict[str, dict] = {}
    if not CORPUS.exists():
        return out

    for tsg in sorted(p for p in CORPUS.iterdir() if p.is_dir()):
        formal = tsg / "formal"
        if not formal.exists():
            continue
        editions = _editions(tsg.name)

        meetings = formal / "meetings"
        if meetings.exists():
            for wg in sorted(p for p in meetings.iterdir() if p.is_dir()):
                derived = wg / "derived"
                if not derived.exists():
                    continue
                acc = _new()
                pick = _picker(tsg.name, wg.name)
                for meeting in sorted(p for p in derived.iterdir() if p.is_dir()):
                    docs = meeting / "Docs"
                    if not docs.exists():
                        continue
                    for tdoc in sorted(p for p in docs.iterdir() if p.is_dir()):
                        _tally(tdoc, acc, pick=pick, editions=editions)
                if acc["folders"] or acc["broken_links"]:
                    out[f"{tsg.name}/meetings/{wg.name}"] = acc

        crs = formal / "change-requests"
        if crs.exists():
            for wg in sorted(p for p in crs.iterdir() if p.is_dir()):
                derived = wg / "derived"
                if not derived.exists():
                    continue
                acc = _new()
                reached = _cr_reached(tsg.name, derived)
                for rel in sorted(p for p in derived.iterdir() if p.is_dir()):
                    for tsg_dir in sorted(p for p in rel.iterdir() if p.is_dir()):
                        for pack in sorted(p for p in tsg_dir.iterdir() if p.is_dir()):
                            _tally(pack, acc, reached=reached if reached is not None else set(),
                                   editions=editions)
                if acc["folders"] or acc["broken_links"]:
                    out[f"{tsg.name}/change-requests/{wg.name}"] = acc

    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true",
                    help="현재 측정치를 baseline 으로 동결 (의도한 갱신에만)")
    ap.add_argument("--strict", action="store_true",
                    help="호환용 — 이 게이트는 항상 불일치 시 exit 1")
    ap.add_argument("--list", metavar="BRANCH",
                    help="해당 분기의 손실 자리 경로를 전부 출력 (지문이 어긋났을 때)")
    args = ap.parse_args()
    try:
        return _run(args)
    except (OSError, UnicodeError, ValueError, RuntimeError, SyntaxError) as error:
        print(f"🔴 코퍼스 묶음 손실 입력·게시 오류: {error}")
        return 1


def _run(args: argparse.Namespace) -> int:

    raw = measure()
    if not raw:
        print("🔴 data/corpus 에서 잴 트리를 찾지 못함 — 게이트가 공허하게 통과할 뻔했다")
        return 1

    if args.list:
        if args.list not in raw:
            print(f"🔴 요청한 측정 분기 없음: {args.list}")
            return 1
        for path in sorted(raw[args.list]["_loss"]):
            print(path)
        return 0

    live = {k: _seal(v) for k, v in raw.items()}

    broken = {k: v["_broken"] for k, v in raw.items() if v["_broken"]}
    if broken:
        n = sum(len(v) for v in broken.values())
        print(f"\n🔴 이름은 문서인데 열리지 않는 링크가 있는 자리 {n:,}건 — "
              f"동결로 덮을 수 있는 종류가 아니다")
        for k in sorted(broken):
            for path in broken[k][:5]:
                print(f"    {k}: {path}")
            if len(broken[k]) > 5:
                print(f"    {k}: … 외 {len(broken[k]) - 5:,}자리")
        return 1

    total_unreachable = sum(v["unreachable"] for v in live.values())
    total_invisible = sum(v["folders_fully_invisible"] for v in live.values())
    print(f"[측정] 분기 {len(live)} · 도달 불가 문서 {total_unreachable} · "
          f"완전 불가시 자리 {total_invisible}")
    for k in sorted(live):
        v = live[k]
        if v["unreachable"] or v["folders_fully_invisible"]:
            print(f"  {k}: 자리 {v['folders']} / 문서 {v['documents']} / "
                  f"불가 {v['unreachable']} (손실 자리 {v['folders_with_loss']} · "
                  f"완전 불가시 {v['folders_fully_invisible']})")

    if args.freeze:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(BASELINE, {"branches": live})
        print(f"\n동결 → {BASELINE.relative_to(PROJECT_ROOT)}")
        return 0

    if not BASELINE.exists():
        print(f"\n🔴 baseline 없음: {BASELINE.relative_to(PROJECT_ROOT)} — --freeze 로 의도해서 만들 것")
        return 1

    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    if not isinstance(baseline, dict) or not isinstance(baseline.get("branches"), dict):
        raise ValueError("baseline의 branches는 object이어야 한다")
    frozen = baseline["branches"]
    drift = []
    for k in sorted(set(frozen) | set(live)):
        a, b = frozen.get(k), live.get(k)
        if a != b:
            drift.append((k, a, b))

    print(f"\n[대조] baseline 분기 {len(frozen)} · 어긋남 {len(drift)}건")
    for k, a, b in drift:
        print(f"  🔴 {k}\n       baseline: {a}\n       실측:     {b}")
        if isinstance(a, dict) and isinstance(b, dict) and \
                a.get("loss_digest") != b.get("loss_digest"):
            print(f"       손실 자리의 구성이 달라졌다 — 어느 자리인지: --list {k}")
        if isinstance(a, dict) and "loss_digest" not in a:
            print("       baseline 에 지문이 없다 (계수만 얼린 낡은 형식) — "
                  "치환을 보지 못하던 자리다. 확인 후 --freeze 로 다시 얼려라.")
    if drift:
        print("\n어긋남은 방향과 무관하게 차단한다. 의도한 변화면 --freeze 로 갱신하고 "
              "무엇이 왜 바뀌었는지 함께 기록할 것 (CLAUDE.md §5.2).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
