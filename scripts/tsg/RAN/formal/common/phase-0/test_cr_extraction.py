#!/usr/bin/env python3
"""CR 묶음 추출기가 고르는 범위와 안쪽 zip 배치를 합성 자료로 시험한다 (RAN2~5 phase-0 `extract/extract_crs.py` · RAN1 `change-requests/06_extract_change_requests.py` 다섯 벌).

붙드는 결함 둘.
- 범위: `source/<Release>/TSG/` 에는 CR 목록(`metadata/cr_list.csv`)이 가리키지 않는 zip · 목록 칸이 `-`
  인 줄의 zip · Rel-15~19 밖 Release 의 zip · 목록 파일이 없는 Release 의 zip 도 있다. 목록은 포털을 긁은
  시점에서 멈춘 것이라, 추출기는 목록으로 거르지 않고 그 zip 을 전부 푼다.
- 안쪽 zip: 묶음 zip 은 CR 마다 WG TDoc zip 을 담고, 그 안에 다시 zip 을 담기도 한다. 안쪽 zip 은
  zip 옆 제 이름 폴더로 끝까지 풀고 zip 은 남긴다. 평평하게 쏟으면 같은 이름 문서를 담은 두 안쪽
  zip 이 서로 덮고, 변환 단계가 담겨 온 `.docx` 를 제 변환본으로 오인한다.
함께 보는 것: 확장자 대소문자 · Deflate64(바깥 · 안쪽) · 다른 판의 꼬리가 남은 zip 은 7z 로 풀고, 잘린 zip 은
목적지를 남기지 않고 실패(종료코드 1)로 센다 · 안쪽 zip 이 잘렸으면 zip 은 남고 그 폴더는 없다 ·
추출 잔재(`__MACOSX/` · `._*`)는 열지 않고 걷어낸다 · 바깥만 풀린 자리를 다시 돌리면 안쪽을 푼다 ·
7z 가 풀지 못한 RAR 는 `rar_archive.extract` 로 한 번 더 연다(RAR 를 만드는 도구가 없어 RAR 서명만 보고
문서 하나를 쓰는 대역으로 바꿔 부르는지만 본다).
번호는 코퍼스에 없는 합성 번호다. 임시 폴더 밖에 산출물을 만들지 않는다.

사용:
    python3 scripts/tsg/RAN/formal/common/phase-0/test_cr_extraction.py
    python3 .../test_cr_extraction.py --source DIR   # DIR/p0_RAN{N}.py 작업본을 배포 자리에 놓은 것처럼 읽는다
"""
import argparse
import contextlib
import csv
import io
import logging
import subprocess
import sys
import tempfile
import types
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
COMMON = ROOT / "scripts" / "common" / "common"
SCRIPTS = {
    "RAN1": "change-requests/06_extract_change_requests.py",
    "RAN2": "extract/extract_crs.py",
    "RAN3": "extract/extract_crs.py",
    "RAN4": "extract/extract_crs.py",
    "RAN5": "extract/extract_crs.py",
}

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(ok), detail))


def doc(tag: str) -> bytes:
    return b"PK\x03\x04" + tag.encode()


def zip_of(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


def deflate64_zip(members: dict[str, bytes]) -> bytes:
    """Deflate64 로 압축한 zip. 표준 라이브러리는 이 방식으로 쓰지 못해 7z 로 만든다."""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for name, data in members.items():
            (t / "in" / name).parent.mkdir(parents=True, exist_ok=True)
            (t / "in" / name).write_bytes(data)
        subprocess.run(["7z", "a", "-tzip", "-mm=Deflate64", str(t / "out.zip"), "."],
                       cwd=t / "in", check=True, capture_output=True)
        data = (t / "out.zip").read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert all(i.compress_type == 9 for i in z.infolist() if not i.is_dir()), "Deflate64 가 아니다"
    return data


TT = zip_of({"38.999 1.1 TT.docx": doc("tt")})
CR1 = zip_of({"R9-9990001 CR.docx": doc("cr1"), "38.999 1.1 TT.zip": TT})
SAME_A = zip_of({"same.docx": doc("a")})
SAME_B = zip_of({"same.docx": doc("b")})
IN64 = zip_of({"R9-9990006.docx": doc("in64")})
INNER64 = deflate64_zip({"R9-9990007.docx": doc("inner64") * 64})
# 받기 범위 안 · 목록에 있는 묶음 — {Release/TSG/파일: 내용}
GOOD = {
    "Rel-15/TSG/RP-999001.zip": zip_of({
        "RP-999001_cover.doc": doc("cover"),
        "R9-9990001.zip": CR1,
        "R9-9990002.zip": SAME_A,
        "R9-9990003.zip": SAME_B,
        "__MACOSX/._R9-9990001.zip": doc("fork"),
        "._R9-9990002.zip": doc("fork"),
    }),
    "Rel-15/TSG/RP-999002.ZIP": zip_of({"R9-9990004.docx": doc("upper")}),
    "Rel-16/TSG/RP-999003.zip": deflate64_zip({"R9-9990005.docx": doc("d64") * 64, "R9-9990006.zip": IN64}),
    "Rel-16/TSG/RP-999004.zip": zip_of({"R9-9990007.zip": INNER64}),
}
_TAIL_NEW = zip_of({"R9-9990008.docx": doc("tail")})
GOOD["Rel-17/TSG/RP-999005.zip"] = _TAIL_NEW + zip_of({"R9-9990008.docx": doc("tail") * 40})[len(_TAIL_NEW):]
# CR 목록이 가리키지 않아도 푸는 zip
GOOD.update({
    "Rel-15/TSG/RP-999011.zip": zip_of({"RP-999011 CR.docx": doc("unlisted")}),   # 목록에 없음
    "Rel-15/TSG/RP-999012.zip": zip_of({"x.docx": doc("dash")}),                 # 목록 칸이 받지 않는 줄
    "Rel-20/TSG/RP-999013.zip": zip_of({"x.docx": doc("rel20")}),                # Rel-15~19 밖 Release
    "Rel-18/TSG/RP-999014.zip": zip_of({"x.docx": doc("nolist")}),               # 목록 파일이 없는 Release
})
LISTS = {
    "Rel-15": [("RP-999001", "u"), ("RP-999002", "u"), ("-", "u"), ("RP-999012", "")],
    "Rel-16": [("RP-999003", "u"), ("RP-999004", "u")],
    "Rel-17": [("RP-999005", "u")],
    "Rel-20": [("RP-999013", "u")],
}
# 기대하는 derived 아래 파일 전부와 그 바이트. 안쪽 zip 은 원본 바이트 그대로 남는다.
WANT = {
    "Rel-15/TSG/RP-999001/RP-999001_cover.doc": doc("cover"),
    "Rel-15/TSG/RP-999001/R9-9990001.zip": CR1,
    "Rel-15/TSG/RP-999001/R9-9990001/R9-9990001 CR.docx": doc("cr1"),
    "Rel-15/TSG/RP-999001/R9-9990001/38.999 1.1 TT.zip": TT,
    "Rel-15/TSG/RP-999001/R9-9990001/38.999 1.1 TT/38.999 1.1 TT.docx": doc("tt"),
    "Rel-15/TSG/RP-999001/R9-9990002.zip": SAME_A,
    "Rel-15/TSG/RP-999001/R9-9990002/same.docx": doc("a"),
    "Rel-15/TSG/RP-999001/R9-9990003.zip": SAME_B,
    "Rel-15/TSG/RP-999001/R9-9990003/same.docx": doc("b"),
    "Rel-15/TSG/RP-999002/R9-9990004.docx": doc("upper"),
    "Rel-16/TSG/RP-999003/R9-9990005.docx": doc("d64") * 64,
    "Rel-16/TSG/RP-999003/R9-9990006.zip": IN64,
    "Rel-16/TSG/RP-999003/R9-9990006/R9-9990006.docx": doc("in64"),
    "Rel-16/TSG/RP-999004/R9-9990007.zip": INNER64,
    "Rel-16/TSG/RP-999004/R9-9990007/R9-9990007.docx": doc("inner64") * 64,
    "Rel-17/TSG/RP-999005/R9-9990008.docx": doc("tail"),
    "Rel-15/TSG/RP-999011/RP-999011 CR.docx": doc("unlisted"),
    "Rel-15/TSG/RP-999012/x.docx": doc("dash"),
    "Rel-20/TSG/RP-999013/x.docx": doc("rel20"),
    "Rel-18/TSG/RP-999014/x.docx": doc("nolist"),
}


def write_tree(src: Path, files: dict[str, bytes], lists: dict[str, list]) -> None:
    for rel, data in files.items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_bytes(data)
    for release, rows in lists.items():
        p = src / release / "metadata" / "cr_list.csv"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["spec_number", "cr_number", "tsg_tdoc", "tsg_tdoc_url"])
            for tdoc, url in rows:
                w.writerow(["38.999", "0001", tdoc, url])


def layout(out: Path) -> dict[str, bytes]:
    if not out.is_dir():
        return {}
    return {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}


def load(path: Path, live: Path, name: str) -> types.ModuleType:
    """`path` 의 소스를 `live` 자리에 놓인 모듈처럼 읽는다."""
    if str(COMMON) not in sys.path:
        sys.path.insert(0, str(COMMON))
    mod = types.ModuleType(name)
    mod.__file__ = str(live)
    sys.modules[name] = mod
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), mod.__dict__)
    return mod


def run_main(mod: types.ModuleType, src: Path, out: Path):
    """추출기 main 을 일꾼 둘로 돌린다. 종료코드(None 이면 0 으로 읽지 않는다)."""
    mod.SOURCE_DIR = src
    mod.EXTRACT_DIR = out
    root_logger = logging.getLogger()
    before = list(root_logger.handlers)
    argv = sys.argv
    sys.argv = ["extract", "--workers", "2"]
    try:
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            rc = mod.main()
    finally:
        sys.argv = argv
        for h in root_logger.handlers[len(before):]:
            root_logger.removeHandler(h)
            h.close()
    return rc


def ran1_resume_cases(mod: types.ModuleType, temporary: Path) -> None:
    """기존 사용자 파일·부분 추출·충돌·중단을 실제 RAN1 main으로 대조한다."""
    source, output = temporary / 'resume-source', temporary / 'resume-output'
    archive = source / 'Rel-19/TSG/RP-999099.zip'
    archive.parent.mkdir(parents=True)
    original = zip_of({'body.txt': b'synthetic body', 'sub/second.txt': b'second'})
    archive.write_bytes(original)
    destination = output / 'Rel-19/TSG/RP-999099'
    destination.mkdir(parents=True)
    user = destination / 'unrelated.txt'
    user.write_bytes(b'existing user file')
    body, second = destination / 'body.txt', destination / 'sub/second.txt'
    rc = run_main(mod, source, output)
    expected = layout(output)
    check('RAN1 사용자 파일만 있는 부분 목적지에서 원본 항목을 보충한다',
          rc == 0 and body.read_bytes() == b'synthetic body' and second.read_bytes() == b'second'
          and user.read_bytes() == b'existing user file')
    check('RAN1 완전한 재실행은 원본 ZIP·기존 추출 바이트를 보존한다',
          run_main(mod, source, output) == 0 and layout(output) == expected and archive.read_bytes() == original)

    body.write_bytes(b'user changed body')
    second.unlink()
    rc = run_main(mod, source, output)
    check('RAN1 충돌은 보충 전에 실패하며 기존 내용과 아직 없는 항목을 보존한다',
          rc == 1 and body.read_bytes() == b'user changed body' and not second.exists()
          and user.read_bytes() == b'existing user file' and archive.read_bytes() == original)
    body.write_bytes(b'synthetic body')
    check('RAN1 충돌을 해소한 재실행은 부족분을 복구한다',
          run_main(mod, source, output) == 0 and layout(output) == expected)

    outside = temporary / 'outside.txt'
    outside.write_bytes(b'protected outside file')
    body.unlink()
    body.symlink_to(outside)
    rc = run_main(mod, source, output)
    check('RAN1 기존 symlink는 따라 쓰지 않고 실패한다',
          rc == 1 and body.is_symlink() and outside.read_bytes() == b'protected outside file')
    body.unlink()
    check('RAN1 symlink 제거 뒤 정상 복구한다', run_main(mod, source, output) == 0 and layout(output) == expected)

    real_link = mod.os.link
    for fault in (OSError, KeyboardInterrupt):
        body.unlink()
        second.unlink()
        calls = 0
        def interrupt_link(src, dest):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise fault('synthetic resume publication fault')
            return real_link(src, dest)
        interrupted = False
        with patch.object(mod.os, 'link', side_effect=interrupt_link):
            try:
                rc = run_main(mod, source, output)
            except KeyboardInterrupt:
                interrupted = True
        check(f'RAN1 {fault.__name__} 보충 실패는 사용자·원본을 보존하고 임시 해제를 회수한다',
              (interrupted if fault is KeyboardInterrupt else rc == 1)
              and body.read_bytes() == b'synthetic body' and not second.exists()
              and user.read_bytes() == b'existing user file' and archive.read_bytes() == original
              and not list(output.rglob('.cr-resume-*')))
        check(f'RAN1 {fault.__name__} 뒤 재실행은 부분 보충을 정상 완료한다',
              run_main(mod, source, output) == 0 and layout(output) == expected)

    before = layout(output)
    archive.write_bytes(b'not an archive')
    damaged = archive.read_bytes()
    check('RAN1 기존 목적지에서 원본이 손상되면 기존 파일을 지우지 않는다',
          run_main(mod, source, output) == 1 and layout(output) == before and archive.read_bytes() == damaged
          and not list(output.rglob('.cr-resume-*')))
    archive.write_bytes(original)
    check('RAN1 원본 복구 뒤 재실행은 기존 바이트와 일치한다',
          run_main(mod, source, output) == 0 and layout(output) == expected)


def one(wg: str, source: Path | None) -> None:
    rel = Path("scripts/tsg/RAN/formal") / wg / "phase-0" / SCRIPTS[wg]
    src = (source / f"p0_{wg}.py") if source else ROOT / rel
    logging.disable(logging.CRITICAL)
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        # 시험용 저장소 뿌리 — 모듈이 쓰는 로그 폴더가 여기 생긴다.
        (t / ".git").mkdir()
        (t / rel).parent.mkdir(parents=True)
        mod = load(src, t / rel, f"extract_crs_{wg}")

        # 1. 범위와 배치
        s1, o1 = t / "s1", t / "o1"
        write_tree(s1, GOOD, LISTS)
        rc = run_main(mod, s1, o1)
        got = layout(o1)
        check(f"{wg} 성공한 실행은 종료코드 0", rc == 0, repr(rc))
        missing = sorted(set(WANT) - set(got))
        extra = sorted(set(got) - set(WANT))
        check(f"{wg} 기대한 파일이 다 있다(안쪽 · 셋째 겹 · CR 목록 밖 · Rel-20 · 목록 파일 없는 Release 포함)", not missing, str(missing))
        check(f"{wg} 기대 밖 파일이 없다(잔재 · 평면 사본)", not extra, str(extra))
        wrong = sorted(k for k, v in WANT.items() if k in got and got[k] != v)
        check(f"{wg} 놓인 파일의 바이트가 원본과 같다(같은 이름 문서끼리 덮지 않음 · 꼬리 판이 아닌 앞 판 · 안쪽 zip 그대로)",
              not wrong, str(wrong))

        # 2. 바깥만 풀린 자리를 다시 돌리면 안쪽을 푼다
        s2, o2 = t / "s2", t / "o2"
        write_tree(s2, {"Rel-15/TSG/RP-999001.zip": GOOD["Rel-15/TSG/RP-999001.zip"]}, {"Rel-15": [("RP-999001", "u")]})
        pre = o2 / "Rel-15/TSG/RP-999001"
        pre.mkdir(parents=True)
        (pre / "R9-9990001.zip").write_bytes(CR1)
        rc = run_main(mod, s2, o2)
        got2 = layout(o2)
        check(f"{wg} 이미 풀린 묶음에서도 안쪽 zip 을 푼다",
              "Rel-15/TSG/RP-999001/R9-9990001/38.999 1.1 TT/38.999 1.1 TT.docx" in got2, str(sorted(got2)))

        # 3. 잘린 zip — 바깥은 목적지를 남기지 않고, 안쪽은 zip 만 남는다. 둘 다 종료코드 1
        s3, o3 = t / "s3", t / "o3"
        cut_outer = GOOD["Rel-15/TSG/RP-999001.zip"]
        cut_outer = cut_outer[: len(cut_outer) // 2]
        cut_inner = CR1[: len(CR1) // 2]
        write_tree(s3, {"Rel-15/TSG/RP-999021.zip": cut_outer,
                        "Rel-15/TSG/RP-999022.zip": zip_of({"R9-9990022.zip": cut_inner, "R9-9990022 ok.docx": doc("ok")})},
                   {"Rel-15": [("RP-999021", "u"), ("RP-999022", "u")]})
        rc = run_main(mod, s3, o3)
        got3 = layout(o3)
        check(f"{wg} 잘린 zip 이 있으면 종료코드 1", rc == 1, repr(rc))
        check(f"{wg} 잘린 바깥 zip 은 목적지를 남기지 않는다", not (o3 / "Rel-15/TSG/RP-999021").exists(), str(sorted(got3)))
        check(f"{wg} 잘린 안쪽 zip 은 zip 만 남고 그 폴더는 없다",
              "Rel-15/TSG/RP-999022/R9-9990022.zip" in got3 and not (o3 / "Rel-15/TSG/RP-999022/R9-9990022").exists(),
              str(sorted(got3)))

        # 4. 7z 가 못 푼 RAR 는 rar_archive 로 연다
        rar = b"Rar!\x1a\x07\x01\x00" + bytes(64)

        def stand_in(archive, dest):
            if Path(archive).read_bytes()[:6] != rar[:6]:
                return False
            Path(dest).mkdir(parents=True, exist_ok=True)
            (Path(dest) / "38.999 RAR.doc").write_bytes(b"rar")
            return True

        s4, o4 = t / "s4", t / "o4"
        write_tree(s4, {"Rel-15/TSG/RP-999031.zip": rar}, {"Rel-15": [("RP-999031", "u")]})
        real, mod.rar_archive = getattr(mod, "rar_archive", None), types.SimpleNamespace(extract=stand_in)
        try:
            rc = run_main(mod, s4, o4)
        finally:
            mod.rar_archive = real
        check(f"{wg} 7z 가 못 푼 RAR 는 rar_archive 로 연다",
              rc == 0 and "Rel-15/TSG/RP-999031/38.999 RAR.doc" in layout(o4), f"{rc} {sorted(layout(o4))}")
        if wg == 'RAN1':
            ran1_resume_cases(mod, t)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", type=Path, help="DIR/p0_RAN{N}.py 작업본을 읽는다")
    args = ap.parse_args()
    for wg in SCRIPTS:
        try:
            one(wg, args.source)
        except Exception as e:  # 옛 판처럼 시험이 기대하는 자리가 없는 코드도 실패로 센다
            check(f"{wg} 시험을 끝까지 돌린다", False, f"{type(e).__name__}: {e}")
    bad = [r for r in RESULTS if not r[1]]
    for label, ok, detail in RESULTS:
        print(("PASS " if ok else "FAIL ") + label + ("" if ok else f"  — {detail[:300]}"))
    print(f"{len(RESULTS) - len(bad)}/{len(RESULTS)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
