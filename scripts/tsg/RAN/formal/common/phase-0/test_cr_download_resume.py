#!/usr/bin/env python3
"""CR 받기(RAN1~5 의 phase-0 `change-requests/03_download_with_aria2c.py` 다섯 벌)가 이어 받지 않는지 합성 자료로 시험한다.

붙드는 결함: 이어 받기가 로컬에 남은 바이트를 원격의 앞부분으로 여겨, 원격이 같은 이름으로 다시
올라온 파일이면 옛 판 앞부분과 새 판 나머지를 이어 붙이는 것. 길이는 새 판과 같아진다.
보는 것: 온전한 ZIP · ZIP 이 아닌 파일은 다시 받지 않는다 · 이어 붙은 ZIP · 받다 만 자리(제어 파일
남음)는 지우고 받을 목록에 넣는다 · 없는 파일은 받을 목록에 넣는다 · 명령에 `--continue=true` 가 없다.

파이썬 zipfile 이 읽지 못한다고 깨진 것이 아니다. Deflate64(압축 방식 9) zip 과, 온전한 zip 한 벌
뒤에 더 길던 다른 판의 꼬리가 남은 zip 은 7z 가 온전히 푼다 — 이것을 깨진 것으로 읽으면 실행마다
지우고 다시 받는다. 항목 이름이 중앙 목록과 지역 머리에서 다른 zip 은 표준 `testzip()` 이 멈추고
7z 도 거부하지만 내용은 온전하다 — 공용 `zip_names.testzip` 이 읽는지 본다. 원격에 올라 있는 판 자체가 깨진 파일도 지우고 실패로 끝내면 다음 실행이 같은
바이트를 또 받는다. 그래서 받은 뒤 깨진 것으로 읽힌 파일은 처음부터 한 번 더 받아(`settle_damaged`)
다시 받은 판이 온전하면 바꾸고, 바이트가 첫 판과 같으면 남기고, 다르거나 받지 못하면 지우는지 본다.
aria2c 는 돌리지 않는다(다시 받기는 가짜 받기 함수로 대신한다). Deflate64 zip 을 만들려고 7z 를 부른다. 번호는 코퍼스에 없는 합성 번호다. 임시 폴더 밖에 산출물을 만들지 않는다.

사용:
    python3 scripts/tsg/RAN/formal/common/phase-0/test_cr_download_resume.py
    python3 .../test_cr_download_resume.py --source DIR   # DIR/RAN{N}.py 작업본을 배포 자리에 놓은 것처럼 읽는다
"""
import argparse
import inspect
import io
import subprocess
import sys
import tempfile
import types
import zipfile
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
WGS = ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5")
RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(ok), detail))


def stored_zip(fill: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        z.writestr("R9-9990000.docx", fill * 40000)
    return buf.getvalue()


def stored_7z() -> bytes:
    """ZIP이 아닌 정상 압축물은 실제 7z로 만들고 끝까지 읽어 확인한다."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "R9-9990000.docx").write_bytes(b"stored document")
        archive = root / "out.7z"
        subprocess.run(["7z", "a", "-t7z", "-mx=0", str(archive),
                        str(root / "R9-9990000.docx")], check=True, capture_output=True)
        subprocess.run(["7z", "t", "-p-", "--", str(archive)],
                       check=True, capture_output=True)
        return archive.read_bytes()


def deflate64_zip() -> bytes:
    """Deflate64 로 압축한 zip. 표준 라이브러리는 이 방식으로 쓰지 못해 7z 로 만든다."""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / "R9-9990000.docx").write_bytes(b"A" * 40000)
        subprocess.run(["7z", "a", "-tzip", "-mm=Deflate64", str(t / "out.zip"), str(t / "R9-9990000.docx")],
                       check=True, capture_output=True)
        data = (t / "out.zip").read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert all(i.compress_type == 9 for i in z.infolist()), "Deflate64 가 아니다"
    return data


def name_mismatch_zip() -> bytes:
    """중앙 목록 이름은 라틴-1 NBSP, 지역 머리 이름은 UTF-8 NBSP 인 zip. 두 이름의 바이트 길이는 같다.

    표준 라이브러리는 ASCII 밖 이름을 UTF-8 비트와 함께 쓰므로, 같은 길이의 ASCII 자리 이름으로 쓴
    뒤 지역 머리(앞)와 중앙 목록(뒤)의 바이트를 바꿔 넣는다. 만든 곳 칸(create_system)을 FAT(0)로
    둔다 — 7z 는 이 칸이 FAT 일 때 두 이름의 차이를 머리 오류로 거부하고, 유닉스(3)이면 통과시킨다.
    7z 가 통과시키는 자료로는 옛 판정(표준 `testzip` → 7z)과 새 판정을 가르지 못한다.
    """
    central, local = b"R9-9990000-\xa02-step.docx", b"R9-9990000\xc2\xa02-step.docx"
    mark = b"#" * len(central)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        info = zipfile.ZipInfo(mark.decode())
        info.create_system = 0
        z.writestr(info, b"m" * 40000)
    raw = buf.getvalue()
    assert raw.count(mark) == 2
    i = raw.index(mark)
    raw = raw[:i] + local + raw[i + len(mark):]
    j = raw.index(mark)
    raw = raw[:j] + central + raw[j + len(mark):]
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "m.zip").write_bytes(raw)
        rc = subprocess.run(["7z", "t", "-p-", "--", str(Path(tmp) / "m.zip")], capture_output=True).returncode
    assert rc != 0, "7z 가 이름 불일치 자료를 통과시킨다"
    return raw


def zip_of_small() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        z.writestr("R9-9990000.docx", b"s" * 1000)
    return buf.getvalue()


def load(wg: str, source: Path | None) -> types.ModuleType:
    live = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-0/change-requests/03_download_with_aria2c.py"
    src = (source / f"{wg}.py") if source else live
    mod = types.ModuleType(f"cr_download_{wg}")
    mod.__file__ = str(live)
    sys.modules[mod.__name__] = mod
    exec(compile(src.read_text(encoding="utf-8"), str(src), "exec"), mod.__dict__)
    return mod


def run(wg: str, source: Path | None) -> None:
    mod = load(wg, source)
    # WG 진입점이 위임하는 실제 구현의 이어받기 옵션을 검사한다.
    engine = inspect.getmodule(mod.fetch_fresh)
    text = Path(engine.__file__).read_text(encoding="utf-8")
    check(f"{wg} 명령에 --continue=true 가 없다", "--continue=true" not in text and "--continue=false" in text)
    pending_entries = getattr(mod, "pending_entries", None)
    if pending_entries is None:
        check(f"{wg} pending_entries 가 있다", False)
        return
    old, new = stored_zip(b"o"), stored_zip(b"n")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        broken = root / "RP-9990099.zip"
        broken.write_bytes(b"Rar!\x1a\x07\x00" + bytes(64))
        source_list = root / "input.txt"
        source_list.write_text(f"https://example.invalid/{broken.name}\n  dir={root}\n  out={broken.name}\n")
        pending, skipped, removed = pending_entries(source_list)
        check(f"{wg} 읽히지 않는 RAR 서명은 정상 압축물로 통과시키지 않는다",
              skipped == 0 and removed == 1 and not broken.exists()
              and any(line.strip() == f"out={broken.name}" for line in pending))
    short = zip_of_small()
    tail = short + new[len(short):]   # 온전한 짧은 판 뒤에 긴 판의 꼬리
    d64 = deflate64_zip()
    mism = name_mismatch_zip()
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        files = {
            "RP-9990001.zip": new,                         # 온전
            "RP-9990002.zip": old[:32768] + new[32768:],   # 이어 붙음
            "RP-9990003.zip": new[:5000],                  # 받다 만 자리
            "RP-9990005.zip": stored_7z(),                  # ZIP 이 아닌 정상 형식
            "RP-9990006.zip": d64,                         # Deflate64
            "RP-9990007.zip": tail,                        # 다른 판의 꼬리가 남음
            "RP-9990008.zip": mism,                        # 항목 이름이 중앙 목록과 지역 머리에서 다름
        }
        for name, data in files.items():
            (d / name).write_bytes(data)
        (d / "RP-9990003.zip.aria2").write_bytes(b"x")
        names = ["RP-9990001.zip", "RP-9990002.zip", "RP-9990003.zip", "RP-9990004.zip", "RP-9990005.zip",
                 "RP-9990006.zip", "RP-9990007.zip", "RP-9990008.zip"]
        inp = d / "input.txt"
        inp.write_text("".join(f"https://example.invalid/{n}\n  dir={d}\n  out={n}\n" for n in names))
        pending, skipped, removed = pending_entries(inp)
        got = sorted(line.strip()[4:] for line in pending if line.strip().startswith("out="))
        want = ["RP-9990002.zip", "RP-9990003.zip", "RP-9990004.zip"]
        check(f"{wg} 받을 목록은 이어 붙은 것 · 받다 만 것 · 없는 것", got == want, f"{got}")
        check(f"{wg} 온전한 ZIP · Deflate64 · 다른 판 꼬리 · 이름 불일치 · ZIP 이 아닌 파일은 건너뛴다",
              skipped == 5, f"{skipped}")
        check(f"{wg} 받을 자리에 남은 바이트와 제어 파일을 지운다",
              removed == 3 and not any((d / n).exists() for n in ("RP-9990002.zip", "RP-9990003.zip", "RP-9990003.zip.aria2")),
              f"{removed}")
        kept = {n: (d / n).read_bytes() if (d / n).is_file() else None
                for n in ("RP-9990001.zip", "RP-9990006.zip", "RP-9990007.zip", "RP-9990008.zip")}
        check(f"{wg} 건너뛴 파일은 그대로", kept == {"RP-9990001.zip": new, "RP-9990006.zip": d64, "RP-9990007.zip": tail,
                                                 "RP-9990008.zip": mism}
              and (d / "RP-9990005.zip").exists())
        check(f"{wg} 받을 목록은 입력 형식 그대로", len(pending) == 9 and pending[0].startswith("https://"))

    settle = getattr(mod, "settle_damaged", None)
    sources_of = getattr(mod, "pending_sources", None)
    check(f"{wg} settle_damaged · pending_sources 가 있다", settle is not None and sources_of is not None)
    if settle is None or sources_of is None:
        return
    good, broken, other = stored_zip(b"g"), new[:5000], new[:6000]
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        plan = {"RP-9990011.zip": good, "RP-9990012.zip": broken, "RP-9990013.zip": other, "RP-9990014.zip": None}
        lines = []
        for name in plan:
            (d / name).write_bytes(broken)      # 처음 받은 판은 넷 다 같은 깨진 바이트
            lines += [f"https://example.invalid/{name}\n", f"  dir={d}\n", f"  out={name}\n"]
        sources = sources_of(lines)
        check(f"{wg} 받을 목록 줄 묶음에서 목적지마다 URL 을 얻는다",
              sources == {d / n: f"https://example.invalid/{n}" for n in plan}, f"{sources}")

        def fake_fetch(url: str, dest: Path) -> bool:
            data = plan[url.rsplit("/", 1)[1]]
            if data is None:
                return False
            dest.write_bytes(data)
            return True

        damaged = [(d / n, "깨짐") for n in plan]
        repaired, upstream, failed = settle(damaged, sources, fetch=fake_fetch)
        check(f"{wg} 다시 받은 판이 온전하면 바꾼다",
              repaired == [d / "RP-9990011.zip"] and (d / "RP-9990011.zip").read_bytes() == good, f"{repaired}")
        check(f"{wg} 다시 받은 판과 바이트가 같으면 원격 판이 깨진 것으로 남긴다",
              [p for p, _ in upstream] == [d / "RP-9990012.zip"] and (d / "RP-9990012.zip").read_bytes() == broken,
              f"{upstream}")
        check(f"{wg} 바이트가 다르거나 받지 못하면 지운다",
              sorted(p.name for p, _ in failed) == ["RP-9990013.zip", "RP-9990014.zip"]
              and not (d / "RP-9990013.zip").exists() and not (d / "RP-9990014.zip").exists(), f"{failed}")
        check(f"{wg} 다시 받은 임시 자리가 남지 않는다",
              sorted(p.name for p in d.iterdir()) == ["RP-9990011.zip", "RP-9990012.zip"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path)
    args = ap.parse_args()
    for wg in WGS:
        run(wg, args.source)
    fails = 0
    for label, ok, detail in RESULTS:
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'} {label}" + ("" if ok or not detail else f" ({detail})"))
    print(f"{len(RESULTS) - fails}/{len(RESULTS)} 통과")
    return 1 if fails or not RESULTS else 0


if __name__ == "__main__":
    sys.exit(main())
