#!/usr/bin/env python3
"""
02_extract_meeting.py — Phase-10 작업 1, 단계 1-2 + 1-3: ZIP 해제 + Cleanup

수집 원본(`source`)의 미팅 데이터를 처리 산출물 슬롯(`derived`)으로 압축 해제하고,
OS 메타파일(__MACOSX, .DS_Store)을 제거한다.

Usage:
    python3 scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/02_extract_meeting.py TSGR2_123

Spec 참조: Phase-0 Step-4 Stage 4-1, Phase-0 Step-5 Stage 5-1
Spec: docs/tsg/RAN/formal/RAN2/phase-10/step1_data-collection.md
Ontology: source 원문과 derived 해제 슬롯을 구별한다.
Cycle: 새 회의 수집 후 해제·OS 메타 정리.
배경: 바깥·안쪽·회의록 해제 실패를 후속 단계에 종료 상태로 전달한다.
LLM 호출: 없음.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
import archive_resume  # noqa: E402
from atomic_io import copy_file_atomic  # noqa: E402
import os_residue  # noqa: E402
import zip_names  # noqa: E402 — 플래그 없이 담긴 UTF-8 이름을 되찾아 푼다
import rar_archive  # noqa: E402 — 7z 가 풀지 못하는 RAR 를 libarchive 로 푼다
import archive_head  # noqa: E402 — `.zip` 이름 파일의 실제 형식을 머리 바이트로 가른다

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import minutes_recognizer  # noqa: E402


def _slots(wg):
    """`meetings/{WG}/{source|derived}` — 슬롯은 WG 뒤에 온다."""
    return (axis.tree_path("corpus", wg=wg, doc_type="meetings", slot="source"),
            axis.tree_path("corpus", wg=wg, doc_type="meetings", slot="derived"))


# 런타임 전역 (main에서 --wg 인자로 설정)
SOURCE_DIR, DERIVED_DIR = _slots("RAN2")

VALID_WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]


def _configure_wg(wg: str) -> None:
    """WG에 따라 전역 경로 재설정."""
    global SOURCE_DIR, DERIVED_DIR
    if wg not in VALID_WGS:
        raise ValueError(f"Unknown WG: {wg}. 허용: {VALID_WGS}")
    SOURCE_DIR, DERIVED_DIR = _slots(wg)

# Cleanup 대상 (Phase-0 Step-5 Stage 5-1)
# 압축 파일에 포함된 OS 메타데이터(`__MACOSX/`, `._*`)와 Word 임시 파일(`~$*`)을
# 문서로 파싱하지 않도록 제거한다. 삭제 대상과 순회 방식은 검증 게이트에서도 사용하는
# `scripts/common/common/os_residue.py`에 정의되어 있다.


# `.zip` 확장자와 실제 압축 형식이 다르거나 파일이 비어 있거나 손상될 수 있다.
# 서버가 대신 반환한 HTML·XML 응답도 구분하여 재수집과 다른 도구를 이용한 복구의
# 판단 근거로 사용할 수 있도록 실패 원인을 집계한다.
ARCHIVE_CAUSES = ("다른형식", "코덱미지원", "빈파일", "다운로드실패", "열리지않음")

# 7z 목록에서 날짜로 시작하는 행을 실제 압축 항목으로 판별한다.
_ENTRY_LINE = re.compile(rb"^[0-9]{4}-[0-9]{2}-[0-9]{2}", re.M)


def archive_cause(zip_path: Path, downloaded: bool = True) -> str:
    """zipfile 이 열지 못한 아카이브가 어느 부류인지 가른다.

    빈 파일은 먼저 구분한다. 서버에서 받은 파일(`downloaded`)의 시작이 HTML·XML이면
    `다운로드실패`로 분류하여 재수집 대상으로 남긴다. 그 외에는 7z가 실제 항목 목록을
    출력하는지 확인한다. 내부 압축 파일에는 서버 응답 판정을 적용하지 않는다.
    """
    if zip_path.stat().st_size == 0:
        return "빈파일"
    if downloaded and archive_head.sniff(zip_path) == "markup":
        return "다운로드실패"
    try:
        cp = subprocess.run(["7z", "l", "-p-", "--", str(zip_path)],
                            capture_output=True, timeout=120)
        if cp.returncode == 0 and _ENTRY_LINE.search(cp.stdout):
            return "다른형식"
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        pass
    return "열리지않음"


def extract_with_7z(zip_path: Path, dest_dir: Path) -> bool:
    """7z 로 `dest_dir` 에 푼다. 종료코드 0 이고 내용이 생겼을 때만 성공이다.

    7z 은 풀지 못한 항목도 자리표 파일을 남기고 오류로 끝내므로 산출물의 존재만으로는
    성공을 가리지 못한다. 풀기 전에 `dest_dir` 를 비운다 — zipfile 이 멈추기 전까지 쓴
    항목이 남아 있으면, 두 도구가 이름 인코딩을 다르게 읽을 때 같은 항목이 두 이름으로
    겹쳐 남는다. 부르는 쪽은 언제나 방금 만든 빈 목적지를 넘긴다.
    """
    shutil.rmtree(dest_dir, ignore_errors=True)
    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        cp = subprocess.run(
            ["7z", "x", "-p-", "-y", f"-o{dest_dir}", "--", str(zip_path)],
            capture_output=True, timeout=600)
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return False
    return cp.returncode == 0 and any(dest_dir.iterdir())


def extract_zip_nested(zip_path: Path, dest_dir: Path, downloaded: bool = True) -> dict:
    """새 목적지에 압축을 해제하고 실패·중단 시 부분 산출물을 제거한다.

    호출자는 기존 결과와 분리된 임시 목적지에 해제한다.
    """
    succeeded = False
    try:
        stats = _extract_zip_nested(zip_path, dest_dir, downloaded)
        succeeded = bool(stats["extracted"])
        return stats
    finally:
        if not succeeded:
            shutil.rmtree(dest_dir, ignore_errors=True)


def _extract_zip_nested(zip_path: Path, dest_dir: Path, downloaded: bool = True) -> dict:
    """
    ZIP 하나를 `dest_dir` 에 푼다. 안쪽 zip 은 `extract_inner_archives` 가 이어서 연다.

    확장자가 `.zip` 이어도 실제 형식이 다르면 7z 로 푼다. zip 이어도 zipfile 이 풀지
    못하면 7z 로 한 번 더 푼다. 형식이 달라서 못 연 것과 파일이 깨져서 못 연 것은
    다른 일이므로 이유별로 따로 센다.

    목록이 나오는 것과 내용이 풀리는 것은 다르다 — 이 저장소의 p7zip(16.02+dfsg)은 RAR
    형식을 알아보아 파일 이름까지 보여 주지만 RAR 압축 해제 코덱이 빠진 배포판이라 RAR 를
    `Unsupported Method` 로 풀지 못한다. 그래서 형식 판정은 목록으로 먼저 하되, 7z 가 풀지 못한 RAR 는 목록이 나왔든
    아니든 libarchive 로 한 번 더 열고(`rar_archive`), 그래도 풀리지 않으면 목록이 나온 것은
    `코덱미지원` 으로 다시 매긴다. `downloaded` 는 서버에서 받은 원본인가이다 — 안쪽 zip 은
    거짓으로 넘긴다(`archive_cause`).
    """
    stats = {"extracted": 0, "skipped": 0, "failed": 0}
    stats.update({c: 0 for c in ARCHIVE_CAUSES})

    if not zipfile.is_zipfile(zip_path):
        cause = archive_cause(zip_path, downloaded)
        # RAR 는 7z 가 목록을 뽑지 못해도(`열리지않음`) libarchive 가 푸는 판이 있어 함께 연다.
        # `rar_archive` 는 RAR 서명이 아닌 파일은 열지 않는다.
        if (cause == "다른형식" and extract_with_7z(zip_path, dest_dir)) or rar_archive.extract(zip_path, dest_dir):
            stats["다른형식"] += 1
            stats["extracted"] += 1
            return stats
        if cause == "다른형식":
            cause = "코덱미지원"
        stats[cause] += 1
        print(f"  [WARN] 아카이브 해제 불가({cause}): {zip_path.name}"
              + (" — 재수집 대상" if cause == "다운로드실패" else ""))
        stats["failed"] += 1
        return stats

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            zip_names.extractall(zf, dest_dir)
        stats["extracted"] += 1
        return stats
    except Exception as e:
        why = e

    # zipfile 이 못 푼 zip 은 7z 로 한 번 더 푼다. zipfile 이 못 읽는 것이 깨졌다는 뜻은
    # 아니다 — Deflate64(압축 방식 9)는 zipfile 이 모르는 방식이라 NotImplementedError 로
    # 멈춘다. 온전한 zip 한 벌 뒤에 더 길던 다른 판의 꼬리(중앙 목록과 끝 기록)가 남은 zip 은
    # zipfile 이 파일 끝의 끝 기록을 따라 그 꼬리의 중앙 목록을 읽어 CRC 오류로 멈추지만,
    # 7z 은 앞의 온전한 한 벌을 CRC 까지 맞게 푼다. 7z 도 못 풀면 실패다.
    if extract_with_7z(zip_path, dest_dir):
        stats["extracted"] += 1
        return stats
    cause = "코덱미지원" if isinstance(why, NotImplementedError) else "열리지않음"
    stats[cause] += 1
    print(f"  [WARN] ZIP 해제 실패({cause}): {zip_path.name} — {why}")
    stats["failed"] += 1
    return stats


def resume_archive(archive: Path, destination: Path, downloaded: bool = True) -> dict:
    """기존 결과와 원본을 대조하고 누락 파일만 추가한다."""
    return archive_resume.resume_archive(
        archive, destination, downloaded,
        extract=extract_zip_nested, cleanup=cleanup_os_metadata)


def extract_inner_archives(root: Path, depth: int = 0, max_depth: int = 10) -> dict:
    """중첩 ZIP의 내용을 대조하고 기존 파일을 보존하며 누락만 보충한다."""
    return archive_resume.extract_inner_archives(
        root, depth, max_depth, resume=resume_archive, cleanup=cleanup_os_metadata,
        classify_path=os_residue.classify_path, causes=ARCHIVE_CAUSES)



def cleanup_os_metadata(target_dir: Path) -> int:
    """해제한 폴더에서 OS 메타데이터·임시 파일을 삭제하고 삭제 항목 수를 반환한다."""
    return os_residue.purge(target_dir)


# 회의록 폴더(`Report/`)에서 풀지 않는 보관 폴더. `Archive/` 는 같은 회의의 옛 판본 묶음이라
# Phase-0 도 풀지 않는다. 같은 이름이면 깊이와 상관없이 건너뛴다.
_SKIP_REPORT_DIRS = {"archive"}


def report_files(report_source: Path) -> list[Path]:
    """`Report/` 아래 처리할 파일. 보관 폴더(`Archive/`) 아래와 추출 잔재는 뺀다."""
    out = []
    for dp, dns, fns in os.walk(report_source):
        dns[:] = sorted(d for d in dns if d.lower() not in _SKIP_REPORT_DIRS)
        here = Path(dp)
        for f in sorted(fns):
            p = here / f
            if os_residue.classify_path(p.relative_to(report_source)) is None:
                out.append(p)
    return out



def _print_causes(total_stats: dict) -> None:
    """열리지 않은 아카이브를 이유별로 보여 준다. 없으면 아무것도 적지 않는다."""
    seen = [(c, total_stats.get(c, 0)) for c in ARCHIVE_CAUSES if total_stats.get(c)]
    for cause, n in seen:
        print(f"    - {cause}: {n}")


def main():
    parser = argparse.ArgumentParser(description="Phase-10: 미팅 ZIP 해제 + Cleanup")
    parser.add_argument("meeting_id", help="미팅 식별자 (예: TSGR2_123, TSGR2_131)")
    parser.add_argument("--wg", default="RAN2", choices=VALID_WGS,
                        help="Working Group (기본: RAN2)")
    args = parser.parse_args()

    _configure_wg(args.wg)

    meeting_id = args.meeting_id
    if (Path(meeting_id).name != meeting_id or meeting_id in ("", ".", "..")
            or "\\" in meeting_id or "\x00" in meeting_id):
        parser.error("meeting_id는 회의 폴더 이름 하나여야 합니다.")
    source_dir = SOURCE_DIR / meeting_id
    derived_dir = DERIVED_DIR / meeting_id

    if not source_dir.is_dir():
        print(f"[ERROR] 수집 원본 폴더 없음: {source_dir}")
        sys.exit(1)

    print(f"=== Phase-10 작업 1: {meeting_id} ZIP 해제 + Cleanup ===\n")

    # 1. Docs/ 폴더 ZIP 해제
    docs_source = source_dir / "Docs"
    docs_derived = derived_dir / "Docs"

    total_stats = {"extracted": 0, "skipped": 0, "failed": 0}
    inner_stats = {"extracted": 0, "failed": 0}

    if docs_source.exists():
        # 대소문자와 관계없이 `.zip` 확장자인 일반 파일을 선택한다.
        zip_files = [
            p for p in docs_source.iterdir()
            if p.is_file() and p.suffix.lower() == ".zip"
        ]
        print(f"[1/3] Docs/ ZIP 해제: {len(zip_files)} files")

        for i, zf in enumerate(sorted(zip_files), 1):
            # ZIP 파일명(확장자 제거)을 폴더명으로 사용
            dest = docs_derived / zf.stem
            stats = resume_archive(zf, dest)
            for k, v in stats.items():
                total_stats[k] = total_stats.get(k, 0) + v
            if not (stats["extracted"] or stats["skipped"]):
                continue
            cleanup_os_metadata(dest)
            for k, v in extract_inner_archives(dest).items():
                inner_stats[k] = inner_stats.get(k, 0) + v

            if i % 100 == 0:
                print(f"  진행: {i}/{len(zip_files)}")

        print(f"  완료: {total_stats['extracted']} 성공, {total_stats['failed']} 실패,"
              f" {total_stats['skipped']} 이미 해제됨")
        _print_causes(total_stats)
        print(f"  안쪽 zip: {inner_stats['extracted']} 성공, {inner_stats['failed']} 실패")
        _print_causes(inner_stats)
    else:
        print("[1/3] Docs/ 폴더 없음, 건너뜀")

    # 2. Report/ 폴더 — zip 은 원본과 같은 상대 자리에 제 이름 폴더로 풀고, 나머지 파일은
    # 같은 상대 자리로 복사한다. Phase-0 `extract_meetings.py` 와 같은 배치다. 평면으로 풀면
    # 판본 zip 들이 같은 이름의 문서를 한 폴더에 겹쳐 써서 어느 판본이 남았는지 잃고,
    # 하위 폴더(`History/` · `Reports/`)의 zip 을 그대로 복사하면 문서가 풀리지 않는다.
    report_stats = {"extracted": 0, "skipped": 0, "failed": 0, "copied": 0}
    report_stats.update({c: 0 for c in ARCHIVE_CAUSES})
    report_sources = sorted(p for p in source_dir.iterdir()
                            if p.is_dir() and minutes_recognizer.is_report_dir(p.name))
    for report_source in report_sources:
        report_derived = derived_dir / report_source.name
        print(f"\n[2/3] {report_source.name}/ 처리")
        for item in report_files(report_source):
            rel = item.relative_to(report_source)
            if item.suffix.lower() != ".zip":
                out = report_derived / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                copy_file_atomic(item, out)
                report_stats["copied"] += 1
                continue
            dest = report_derived / rel.parent / item.stem
            stats = resume_archive(item, dest)
            for k, v in stats.items():
                report_stats[k] = report_stats.get(k, 0) + v
            if not (stats["extracted"] or stats["skipped"]):
                continue
            cleanup_os_metadata(dest)
            for k, v in extract_inner_archives(dest).items():
                inner_stats[k] = inner_stats.get(k, 0) + v
    if report_sources:
        print(f"  zip: {report_stats['extracted']} 성공, {report_stats['failed']} 실패,"
              f" {report_stats['skipped']} 이미 해제됨 · 복사: {report_stats['copied']}")
        _print_causes(report_stats)
    else:
        print("\n[2/3] 회의록 폴더 없음, 건너뜀")

    # 3. Cleanup
    print("\n[3/3] OS 메타파일 Cleanup")
    removed = cleanup_os_metadata(derived_dir)
    print(f"  삭제: {removed} items")

    # 결과 요약
    file_count = sum(1 for _ in derived_dir.rglob("*") if _.is_file())
    dir_count = sum(1 for _ in derived_dir.rglob("*") if _.is_dir())
    print("\n=== 완료 ===")
    print(f"  경로: {derived_dir}")
    print(f"  파일: {file_count}, 디렉토리: {dir_count}")
    print(f"  ZIP 해제: {total_stats['extracted']} 성공, {total_stats['failed']} 실패")
    _print_causes(total_stats)
    print(f"  Cleanup: {removed} items 삭제")
    return 1 if (total_stats["failed"] + inner_stats["failed"]
                 + report_stats["failed"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
