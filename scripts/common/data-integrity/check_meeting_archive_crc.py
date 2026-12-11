#!/usr/bin/env python3
"""회의 목록·회의록·의제 등 ZIP 기반 파일의 CRC를 검사한다.

원격 파일이 같은 이름으로 갱신된 후 기존 파일에 이어받으면 이전 내용과 새 내용이
섞일 수 있다. 최종 크기가 맞더라도 CRC 검사는 실패할 수 있으므로 내용을 확인한다.

RAN 파티션의 회의 `source`·`derived` 디렉토리에서 첫 네 바이트가
`PK\x03\x04`인 파일을 검사한다(xlsx·docx·pptx·zip).
TDoc ZIP은 수집·해제 단계에서 검사하므로 다음 경로는 제외한다.
- `source/<회의>/Docs/` 직속 ZIP.
- `derived/<회의>/Docs/<폴더>/` 아래의 해제 결과.

`zip_names.testzip`으로 ZIP 구성원을 읽으며 CRC를 대조한다. 중앙 디렉토리와
로컬 헤더의 파일명이 다른 경우에는 로컬 헤더 이름으로 읽는다. 이 검사가 실패하면
`7z t`를 실행하고, 종료 코드가 0인 경우 읽을 수 있는 파일로 판정한다.
이는 zipfile이 지원하지 않는 압축 방식도 처리하기 위한 대체 검사다.
ZIP 형식이 아닌 PDF·옛 Word·HTML은 이 검사의 대상에 포함하지 않는다.

선택한 모든 파티션에서 검사 대상이 1건 이상이고 오류가 없으면 exit 0이다.
손상, 읽기 오류, 검사 대상 0건은 exit 1이다. 손상된 파일은 이어받기를 사용하지 않고
처음부터 다시 받은 후 검사한다. 다시 받은 바이트도 같으면 원격 파일 상태를 확인한다.

사용:
    python3 scripts/common/data-integrity/check_meeting_archive_crc.py
    python3 scripts/common/data-integrity/check_meeting_archive_crc.py --wg RAN3
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
import zip_names  # noqa: E402 — 중앙 디렉토리와 로컬 헤더의 파일명이 다른 ZIP도 읽는다

ZIP_HEAD = b"PK\x03\x04"


def seven_zip_reads(path: Path) -> bool:
    """`7z t` 가 종료코드 0 으로 끝나는가. 7z 를 부르지 못하거나 시간 안에 끝나지 않으면 거짓."""
    try:
        cp = subprocess.run(["7z", "t", "-p-", "--", str(path)], capture_output=True, timeout=600)
    except (subprocess.TimeoutExpired, OSError):
        return False
    return cp.returncode == 0


def scan(wg: str) -> tuple[int, list[tuple[str, str]]]:
    """(읽은 ZIP 형식 파일 수, [(경로, 사유)])."""
    checked = 0
    bad: list[tuple[str, str]] = []
    def unreadable(error: OSError) -> None:
        bad.append((str(error.filename or wg), f"{type(error).__name__}: {error}"))

    for slot in axis.SLOTS:
        top = axis.tree_path("corpus", wg=wg, doc_type="meetings", slot=slot, root=PROJECT_ROOT)
        try:
            if not top.is_dir():
                continue
            meetings = sorted(os.listdir(top))
        except OSError as exc:
            unreadable(exc)
            continue
        for meeting in meetings:
            mdir = top / meeting
            try:
                is_directory = mdir.is_dir()
            except OSError as exc:
                unreadable(exc)
                continue
            if not is_directory:
                continue
            for dirpath, dirnames, filenames in os.walk(mdir, onerror=unreadable):
                rel = Path(dirpath).relative_to(mdir).parts
                if slot == "derived" and rel == ("Docs",):
                    dirnames[:] = []  # TDoc zip 을 푼 산출
                dirnames.sort()
                for fn in sorted(filenames):
                    if slot == "source" and rel == ("Docs",) and fn.lower().endswith(".zip"):
                        continue  # TDoc zip
                    p = Path(dirpath) / fn
                    shown = str(p.relative_to(PROJECT_ROOT))
                    why = None
                    try:
                        with p.open("rb") as fh:
                            if fh.read(4) != ZIP_HEAD:
                                continue
                        checked += 1
                        with zipfile.ZipFile(p) as z:
                            member = zip_names.testzip(z)
                        if member is not None:
                            why = f"CRC 불일치 {member}"
                    except (OSError, zipfile.BadZipFile, zlib.error, EOFError,
                            NotImplementedError, ValueError, RuntimeError) as e:
                        why = f"{type(e).__name__}: {str(e)[:120]}"
                    if why is not None and not seven_zip_reads(p):
                        bad.append((shown, why))
    return checked, bad


def main() -> int:
    ap = argparse.ArgumentParser(description="회의 폴더 ZIP 형식 파일 CRC 검사")
    ap.add_argument("--wg", choices=axis.ALL_PARTITIONS, action="append",
                    help="이 파티션만 (여러 번 줄 수 있다)")
    args = ap.parse_args()

    total = 0
    bad_all: list[tuple[str, str]] = []
    for wg in args.wg or axis.ALL_PARTITIONS:
        checked, bad = scan(wg)
        print(f"{wg:8s} 읽음 {checked:5d} · 깨짐 {len(bad)}")
        total += checked
        bad_all.extend(bad)
        if checked == 0:
            bad_all.append((wg, "ZIP 형식 검사 대상 0"))

    if total == 0:
        print("[FAIL] ZIP 형식 파일을 하나도 읽지 못했다 — 깨짐 0 이 아니라 검사 대상 0 이다.")
        return 1
    if not bad_all:
        print(f"[PASS] 회의 폴더 ZIP 형식 파일 {total:,}개 CRC 이상 없음")
        return 0
    print(f"[FAIL] 파일 무결성·관측 범위 문제 {len(bad_all)}건")
    for path, why in bad_all:
        print(f"      {path}  ({why})")
    print("\n  읽기 권한·선택한 파티션 경로를 확인하고, 깨진 파일은 원격에서 처음부터 다시 받는다.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
