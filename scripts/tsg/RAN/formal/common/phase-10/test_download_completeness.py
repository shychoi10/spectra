#!/usr/bin/env python3
"""회의 문서의 다운로드 완료 판정과 손상 ZIP 처리의 회귀 검사.

파일 이름과 `.aria2` 제어 파일의 유무만으로 완료를 판정하면 중단된 다운로드를
완료로 잘못 처리할 수 있다. 합성 파일의 바이트 수와 목록에 표시된 크기를 비교하고,
1024 단위·소수 한 자리 버림·쉼표 소수점 등 목록의 크기 표기를 검사한다.

파일 길이가 같아도 내용이 손상될 수 있으므로 ZIP CRC 검사도 확인한다.
Deflate64, 이전 파일의 후행 바이트, ZIP 헤더의 파일명 차이 사례를 구분하고,
`zip_names.testzip`과 7z의 처리 결과를 확인한다. `settle_damaged` 검사는 다시 받은
파일이 정상일 때 교체하고, 같은 손상이 반복되면 보존하며, 다른 손상이면 제거하는지 본다.

합성 표본이 기존의 잘못된 판정을 재현하는지 먼저 확인한 뒤,
RAN1~RAN5의 진입점에 같은 입력과 기대 결과를 적용한다.

Usage:
    python3 scripts/tsg/RAN/formal/common/phase-10/test_download_completeness.py
    python3 .../test_download_completeness.py --source DIR   # DIR/RAN{N}.py 작업본을 배포 자리에 놓은 것처럼 읽는다
"""

import argparse
import contextlib
import io
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]
RESULTS: list[tuple[str, bool, str]] = []

# (바이트 수, 크기 칸, 기대) — 기대 None 은 칸을 읽지 못함
SIZE_CASES = [
    (1024, "1,0 KB", True),
    (1126, "1,0 KB", True),        # 1.0996 KB — 버림이면 1,0
    (1126, "1,1 KB", False),       # 반올림으로 읽으면 맞는 것처럼 보인다
    (126259, "123,2 KB", True),
    (126259, "123,3 KB", False),
    (27000000, "26367,1 KB", True),  # 수십 MB 도 KB 로 적힌다
    (1460, "123,2 KB", False),     # 앞부분만 받은 파일
    (126259, "123.2 KB", True),    # 마침표 소수점도 읽는다
    (512, "512,0 B", True),
    (126259, "-", None),
    (126259, "123 KB", None),
]

LISTING = """<table>
<tr><td></td><td></td><td><a class="file" href="/ftp/x/Docs/D-0001.zip">D-0001.zip</a></td><td></td><td>123,2 KB</td></tr>
<tr><td></td><td></td><td><a href="/ftp/x/Docs/Archive">Archive</a></td><td></td><td></td></tr>
<tr><td></td><td></td><td><a class="file" href="/ftp/x/Docs/D%200002.zip">D 0002.zip</a></td><td></td><td>1,0 KB</td></tr>
</table>"""


def check(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(ok), detail))


def stored_zip(fill: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        z.writestr("xl/worksheets/sheet1.xml", fill * 40000)
    return buf.getvalue()


def deflate64_zip() -> bytes:
    """Deflate64 로 압축한 zip. 표준 라이브러리는 이 방식으로 쓰지 못해 7z 로 만든다."""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / "sheet1.xml").write_bytes(b"A" * 40000)
        subprocess.run(["7z", "a", "-tzip", "-mm=Deflate64", str(t / "out.zip"), str(t / "sheet1.xml")],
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


def load(wg: str, source: Path | None):
    """WG 사본을 읽어 들인다. 사본끼리 `core` 모듈명이 같아 매번 비워야 한다."""
    for key in [k for k in sys.modules if k == "core" or k.startswith("core.")]:
        del sys.modules[key]
    live = PROJECT_ROOT / "scripts/tsg/RAN/formal" / wg / "phase-10/data-collection/01_download_meeting.py"
    path = (source / f"{wg}.py") if source else live
    mod = type(sys)(f"download_meeting_{wg}")
    mod.__file__ = str(live)
    sys.modules[mod.__name__] = mod
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), mod.__dict__)
    return mod


def main_controls(m, wg: str) -> None:
    """선택한 WG의 실제 entrypoint를 임시 파일·가짜 전송으로 연결한다."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        meeting = f"TSGR{wg[-1]}_123"
        configure = m._configure_wg

        def configure_temporary(wg):
            configure(wg)
            m.SOURCE_DIR, m.LOGS_DIR = root / "source", root / "logs"

        urls = [f"{m.BASE_FTP_URL}{meeting}/Docs/input.txt",
                f"{m.BASE_FTP_URL}{meeting}/Report/Final_MeetingReport_{wg}_123.docx"]
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w") as archive:
            archive.writestr("word/document.xml", "<document/>")
        contents = [b"input", payload.getvalue()]

        def listing(url, **kwargs):
            if url == f"{m.BASE_FTP_URL}{meeting}/":
                cells = '<a href="Report/">Report</a>'
                size = ""
            else:
                index = 0 if url.endswith("Docs/") else 1
                cells = f'<a class="file" href="{urls[index]}">file</a>'
                size = f"{len(contents[index])},0 B"
            return type("Response", (), {"text": f"<tr><td/><td/><td>{cells}</td><td/><td>{size}</td></tr>",
                                        "raise_for_status": lambda _: None})()

        def download(command, **kwargs):
            assert command[0] == "aria2c"
            for url, content in zip(urls, contents):
                destination = m.SOURCE_DIR / meeting / m.meeting_relative_path(meeting, url)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(content)
            return type("Completed", (), {"returncode": 0})()

        def run(*arguments):
            with patch.object(sys, "argv", [m.__file__, *arguments]), contextlib.redirect_stdout(io.StringIO()):
                try:
                    return m.main()
                except SystemExit as error:
                    return error.code

        session = Mock()
        session.get.side_effect = listing
        with patch.object(m, "_configure_wg", configure_temporary), patch.object(m, "SESSION", session), \
                patch.object(m.shutil, "which", return_value="synthetic aria2c"), \
                patch.object(m.subprocess, "run", side_effect=download):
            code = run(meeting)
            before = {p: p.read_bytes() for p in m.SOURCE_DIR.rglob("*") if p.is_file()}
            check(f"{wg} 실제 main 목록→input→가짜 aria2→CRC 정상·종료",
                  code is None and len(before) == 2 and session.close.call_count == 1)
            code = run(meeting)
            check(f"{wg} 실제 main 재실행 보유 파일 보존·종료",
                  code is None and session.close.call_count == 2
                  and all(p.read_bytes() == content for p, content in before.items()))
            for error_type in [m.requests.ConnectionError, KeyboardInterrupt]:
                session.get.side_effect = error_type("synthetic listing failure")
                closed = session.close.call_count
                raised = False
                try:
                    code = run(meeting)
                except KeyboardInterrupt:
                    raised = True
                check(f"{wg} 실제 main 목록 {error_type.__name__} 종료·기존 파일 보존",
                      (raised if error_type is KeyboardInterrupt else code == 1)
                      and session.close.call_count == closed + 1
                      and all(p.read_bytes() == content for p, content in before.items()))
            session.get.side_effect = listing
            check(f"{wg} 실제 main 목록 오류 이후 재시도", run(meeting) is None)
            for operation in ["fsync", "replace"]:
                for error_type in [OSError, KeyboardInterrupt]:
                    output = root / "aria2-input.txt"
                    output.write_bytes(b"existing input\n")
                    raised = False
                    try:
                        with patch.object(m.os, operation, side_effect=error_type("synthetic publication failure")):
                            m.generate_aria2c_input(meeting, urls, output)
                    except error_type:
                        raised = True
                    check(f"{wg} input {operation}/{error_type.__name__} 보존·정리·재시도",
                          raised and output.read_bytes() == b"existing input\n"
                          and not list(root.glob(".*.tmp"))
                          and m.generate_aria2c_input(meeting, urls, output) == 2)


def run(wg: str, source: Path | None) -> None:
    m = load(wg, source)

    for n_bytes, listed, want in SIZE_CASES:
        got = m.listed_size_agrees(n_bytes, listed)
        check(f"{wg} 크기 칸 {n_bytes}B ~ {listed!r}", got is want, f"got={got} want={want}")

    files, subdirs, sizes = m.parse_listing(LISTING, "https://example.invalid/ftp/x/Docs/")
    check(f"{wg} 목록: 파일 둘 · 하위 디렉토리 하나", len(files) == 2 and subdirs == ["Archive"],
          f"files={files} subdirs={subdirs}")
    check(f"{wg} 목록: 파일마다 크기 칸", sorted(sizes.values()) == ["1,0 KB", "123,2 KB"], str(sizes))

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "full.zip").write_bytes(bytes(126259))
        (d / "cut.zip").write_bytes(bytes(1460))            # 제어 파일 없이 잘린 파일
        (d / "partial.zip").write_bytes(bytes(1460))
        (d / "partial.zip.aria2").write_bytes(b"x")         # 받는 중
        (d / "odd.zip").write_bytes(bytes(10))              # 칸을 못 읽음
        listed = {"full.zip": "123,2 KB", "cut.zip": "123,2 KB",
                  "partial.zip": "123,2 KB", "odd.zip": "-"}

        old = m.held_files(d)
        check(f"{wg} 표본 판별력: 잘린 파일이 제어 파일 규칙만으로는 보유", "cut.zip" in old, str(sorted(old)))

        held = m.held_files(d, listed)
        check(f"{wg} 보유 = 길이가 맞는 것 + 칸을 못 읽은 것", held == {"full.zip", "odd.zip"}, str(sorted(held)))

        short, unreadable = m.short_files(d, listed, {"full.zip", "cut.zip", "odd.zip"})
        check(f"{wg} 어긋남·못 읽음 구분", short == ["cut.zip"] and unreadable == ["odd.zip"],
              f"short={short} unreadable={unreadable}")

        log = ""
        wanted = {name: f"https://example.invalid/{name}" for name in listed}
        ok, _, reason = m.resolve_aria2c_outcome(wanted, d, log, listed)
        check(f"{wg} 잘린 파일이 남으면 완결이 아니다", not ok, reason)

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        old, new = stored_zip(b"A"), stored_zip(b"B")
        (d / "list.xlsx").write_bytes(new)
        (d / "spliced.xlsx").write_bytes(old[:32768] + new[32768:])   # 옛 판 앞부분 위에 이어 받음
        (d / "cut.xlsx").write_bytes(new[:20000])
        (d / "report.pdf").write_bytes(b"%PDF-1.4" + bytes(100))
        (d / "d64.xlsx").write_bytes(deflate64_zip())
        short = stored_zip(b"C")
        longer = stored_zip(b"DD")
        (d / "tail.xlsx").write_bytes(short + longer[len(short):])   # 짧은 판으로 덮어쓴 자리
        (d / "mism.zip").write_bytes(name_mismatch_zip())   # 항목 이름이 중앙 목록과 지역 머리에서 다름
        listed = {"list.xlsx": "39,2 KB", "spliced.xlsx": "39,2 KB"}
        check(f"{wg} 표본 판별력: 이어 붙인 파일이 길이 판정은 통과",
              len(old) == len(new) and m.held_files(d, listed) >= {"list.xlsx", "spliced.xlsx"},
              f"{len(old)} {len(new)} {sorted(m.held_files(d, listed))}")
        judge = getattr(m, "damaged_archives", lambda *_: [])
        names = ["list.xlsx", "spliced.xlsx", "cut.xlsx", "report.pdf", "d64.xlsx", "tail.xlsx", "mism.zip"]
        zipfile_only = set()
        for name in names:
            try:
                with zipfile.ZipFile(d / name) as z:
                    if z.testzip() is not None:
                        zipfile_only.add(name)
            except Exception:
                zipfile_only.add(name)
        check(f"{wg} 표본 판별력: Deflate64 · 꼬리 남은 ZIP · 이름 불일치 ZIP 을 zipfile 은 거부",
              {"d64.xlsx", "tail.xlsx", "mism.zip"} <= zipfile_only, str(sorted(zipfile_only)))
        got = {name for name, _ in judge(d, names)}
        check(f"{wg} 이어 붙인 · 잘린 ZIP 은 깨진 것으로, 온전한 ZIP · Deflate64 · 꼬리 남은 ZIP · "
              "이름 불일치 ZIP · ZIP 이 아닌 형식은 그대로", got == {"spliced.xlsx", "cut.xlsx"}, str(sorted(got)))

    settle = getattr(m, "settle_damaged", None)
    check(f"{wg} 깨진 것으로 읽힌 파일을 다시 받아 가르는 자리가 있다", settle is not None)
    if settle is not None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "Docs").mkdir()
            good, broken = stored_zip(b"G"), stored_zip(b"G")[:20000]
            other = stored_zip(b"H")[:20000]
            plan = {"Docs/fixed.zip": good, "Docs/upstream.zip": broken,
                    "Docs/drift.zip": other, "Docs/nofetch.zip": None}
            for name in plan:
                (d / name).write_bytes(broken)
            wanted = {name: f"https://example.invalid/{name}" for name in plan}

            def fake_fetch(url: str, dest: Path) -> bool:
                data = plan[url.removeprefix("https://example.invalid/")]
                if data is None:
                    return False
                dest.write_bytes(data)
                return True

            damaged = [(name, "합성") for name in plan]
            repaired, upstream, failed = settle(d, damaged, wanted, fetch=fake_fetch)
            check(f"{wg} 다시 받은 판이 온전하면 그 판으로 바꾼다",
                  repaired == ["Docs/fixed.zip"] and (d / "Docs/fixed.zip").read_bytes() == good, str(repaired))
            check(f"{wg} 다시 받은 판이 바이트까지 같으면 원격 판이 깨진 것이라 남긴다",
                  [n for n, _ in upstream] == ["Docs/upstream.zip"] and (d / "Docs/upstream.zip").is_file(),
                  str(upstream))
            check(f"{wg} 두 판이 다르거나 다시 받지 못하면 지우고 실패로 둔다",
                  sorted(n for n, _ in failed) == ["Docs/drift.zip", "Docs/nofetch.zip"]
                  and not (d / "Docs/drift.zip").exists() and not (d / "Docs/nofetch.zip").exists(),
                  str(failed))
            check(f"{wg} 다시 받은 임시 자리를 남기지 않는다",
                  sorted(p.name for p in (d / "Docs").iterdir()) == ["fixed.zip", "upstream.zip"],
                  str(sorted(p.name for p in (d / "Docs").iterdir())))

    text = ((source / f"{wg}.py") if source else Path(m.__file__)).read_text(encoding="utf-8")
    check(f"{wg} aria2c 는 이어 받지 않는다", "--continue=true" not in text and "--continue=false" in text)
    if wg in {"RAN1", "RAN2"}:
        main_controls(m, wg)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path)
    args = ap.parse_args()
    RESULTS.clear()
    for wg in WGS:
        run(wg, args.source)
    fails = [r for r in RESULTS if not r[1]]
    for label, ok, detail in RESULTS:
        if not ok:
            print(f"FAIL {label}: {detail}")
    print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} 통과")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
