#!/usr/bin/env python3
"""
RAN5 회의 자료 중 받지 못한 파일 찾기

collect_urls.py 가 쓴 aria2c 입력 파일(`urls_aria2.txt`)의 항목마다 `dir=`/`out=` 자리에 파일이
있는지 본다. 파일이 없거나 `.aria2` 제어 파일이 남아 있으면(받다 만 파일) 빠진 것으로 센다.
빠진 항목은 같은 형식으로 `urls_aria2_missing.txt` 에 쓰고 exit 1 로 끝난다 — 그 파일을 입력으로
aria2c 를 다시 돌리면 빠진 것만 받는다. 빠진 것이 없으면 빈 목록으로 바꾼다.
이 스크립트는 받다 만 파일과 제어 파일을 보존한다. 재다운로드 시 제어 파일이 있으면 aria2c 는 이어 받는다.

`dir=` 는 저장소 루트 기준 상대경로라 저장소 루트에 붙여 확인한다.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

WG = "RAN5"
URLS_DIR = axis.tree_path("logs", wg=WG, phase="phase-0") / "urls"
URLS_FILE = URLS_DIR / "urls_aria2.txt"
OUTPUT_FILE = URLS_DIR / "urls_aria2_missing.txt"


def parse_aria2_input(filename):
    """aria2c 입력 파일에서 (url, dir, out) 항목을 읽는다. URL 줄 다음에 `dir=` · `out=` 줄이 온다."""
    expected_files = []

    with open(filename, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    i = 0
    while i < len(lines):
        line = lines[i].strip()

        if line and not lines[i].startswith(' '):
            url = line
            if i + 2 < len(lines) and lines[i + 1].strip().startswith('dir=') and lines[i + 2].strip().startswith('out='):
                expected_files.append({
                    'url': url,
                    'dir': lines[i + 1].strip()[4:],
                    'filename': lines[i + 2].strip()[4:],
                })
                i += 3
                continue

        i += 1

    return expected_files


def is_missing(file_info):
    """파일이 없거나 받다 만 채(`.aria2` 제어 파일이 남음)면 빠진 것이다."""
    target = PROJECT_ROOT / file_info['dir'] / file_info['filename']
    control = target.with_name(target.name + ".aria2")
    return not target.is_file() or control.exists()


def write_missing_urls(missing_files, output_file):
    """Write missing file URLs to aria2c input file"""
    # 선언한 출력 디렉토리는 이 자리에서 실재하게 만든다.
    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        for file_info in missing_files:
            f.write(f"{file_info['url']}\n")
            f.write(f"  dir={file_info['dir']}\n")
            f.write(f"  out={file_info['filename']}\n")


def main():
    print("=" * 70)
    print("RAN5 Missing Files Analysis")
    print("=" * 70)

    print(f"\nParsing expected files from: {URLS_FILE}")
    if not URLS_FILE.is_file():
        print("✗ 입력 파일이 없다 — collect_urls.py 를 먼저 돌린다")
        return 1
    expected_files = parse_aria2_input(URLS_FILE)
    print(f"  Total expected files: {len(expected_files)}")
    if not expected_files:
        print("✗ 입력 파일에 항목이 없다")
        return 1

    missing_files = [f for f in expected_files if is_missing(f)]
    found_count = len(expected_files) - len(missing_files)

    print(f"\n{'=' * 70}")
    print("Results:")
    print(f"  Found: {found_count}")
    print(f"  Missing: {len(missing_files)}")
    print(f"{'=' * 70}\n")

    if not missing_files:
        # 빈 목록으로 바꾼다. 쓰지 않으면 지난 실행의 누락 목록이 남아 이미 받은 것을 다시 가리킨다.
        write_missing_urls([], OUTPUT_FILE)
        print("✓ All files downloaded")
        return 0

    print("Sample of missing files (first 10):")
    for i, file_info in enumerate(missing_files[:10], 1):
        print(f"  {i}. {file_info['dir']}/{file_info['filename']}")
    if len(missing_files) > 10:
        print(f"  ... and {len(missing_files) - 10} more")

    write_missing_urls(missing_files, OUTPUT_FILE)
    print(f"\n✗ Missing file URLs written to: {OUTPUT_FILE}")
    print(f"  다시 받기: aria2c -i {OUTPUT_FILE} --continue=false --auto-file-renaming=false")
    return 1


if __name__ == '__main__':
    sys.exit(main())
