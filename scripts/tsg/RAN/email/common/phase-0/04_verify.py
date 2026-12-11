#!/usr/bin/env python3
"""
ETSI 메일 크롤링 결과 검증

수집 완료 후 데이터 무결성 확인:
- 아카이브 수, 메시지 인덱스 수, 실제 파일 수 비교
- 연도별 커버리지 리포트
- 실패 메시지 통계

종료 코드: 입력 목록 손상·부재 또는 messages/ 에 남은 실패(common.FAILED_FILE_STATUSES)가 있으면 1, 잘못된 WG 이름이면 2,
그 밖에는 0. 기본 모드는 부분 수집 진행을 허용한다. --require-complete는 인덱스의 모든 메시지 파일과 신원 일치를 요구한다.

Usage:
    python3 scripts/tsg/RAN/email/common/phase-0/04_verify.py --wg RAN2
    python3 scripts/tsg/RAN/email/common/phase-0/04_verify.py --wg ALL
"""

import sys
import json
import argparse
from collections import defaultdict
from pathlib import Path

# 경로 헬퍼·WG 목록은 common.py가 단일 출처 (6단위: RAN1~5·TSG_RAN)
from common import WG_LIST_NAMES, FAILED_FILE_STATUSES, source_path

_PROJECT = next(p for p in Path(__file__).resolve().parents
                if (p / "scripts/common/common/email_message_index.py").is_file())
sys.path.insert(0, str(_PROJECT / "scripts/common/common"))
from email_message_index import archive_code_year_month, index_identities, load_archive_records  # noqa: E402
from email_fetch_status import message_record_status  # noqa: E402


def verify_wg(wg_key):
    """특정 WG 검증 리포트 생성"""
    data_dir = source_path(wg_key)

    archives_path = data_dir / "archives.jsonl"
    index_path = data_dir / "message_index.jsonl"
    messages_dir = data_dir / "messages"

    print(f"\n{'='*60}")
    print(f"[{wg_key}] 검증 리포트")
    print(f"{'='*60}")

    # 1. 아카이브 수
    input_errors = []
    try:
        archive_count = len(load_archive_records(archives_path, require_url=True))
    except (OSError, ValueError) as exc:
        archive_count = 0
        input_errors.append(str(exc))
    print(f"  아카이브 수: {archive_count}")

    # 2. 메시지 인덱스 수
    identities = {}
    try:
        if not index_path.exists():
            raise ValueError(f'{index_path}: 메시지 인덱스가 없습니다')
        identities = index_identities(index_path)
        if not identities:
            raise ValueError(f'{index_path}: 메시지 인덱스가 비어 있습니다')
    except (OSError, ValueError) as exc:
        input_errors.append(str(exc))
    index_count = sum(len(ids) for ids in identities.values())
    print(f"  메시지 인덱스: {index_count}")
    for error in input_errors:
        print(f'  ✗ 입력 목록: {error}')

    # 파일 개수만으로는 다른 메시지가 누락분을 대신할 수 있으므로 신원을 대조한다.
    expected = {(code, msg_id) for code, ids in identities.items() for msg_id in ids}
    observed = set()
    file_count = failed_files = identity_errors = 0
    identity_samples = []
    status_counts = defaultdict(int)
    if messages_dir.exists():
        for f in sorted(messages_dir.rglob("*.json")):
            file_count += 1
            try:
                if f.is_symlink():
                    raise ValueError("메시지 파일은 심볼릭 링크를 사용할 수 없습니다")
                record = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError):
                record = None
            status = message_record_status(record)
            status_counts[status] += 1
            if status in FAILED_FILE_STATUSES:
                failed_files += 1
            relative = f.relative_to(messages_dir)
            identity = (relative.parts[0], f.stem)
            valid = (len(relative.parts) == 2 and identity in expected
                     and isinstance(record, dict)
                     and record.get("archive_code") == identity[0]
                     and record.get("msg_id") == identity[1]
                     and record.get("wg") in (None, wg_key))
            if valid:
                observed.add(identity)
            else:
                identity_errors += 1
                if len(identity_samples) < 5:
                    identity_samples.append(str(relative))
    missing = len(expected - observed)
    coverage = len(observed) / index_count * 100 if index_count else 0
    complete = not missing and not identity_errors and not failed_files and not input_errors
    print(f"  실제 파일 수: {file_count} / {index_count}; 신원 일치 {len(observed)} ({coverage:.1f}%)")
    if missing or identity_errors:
        print(f"  미수집·신원 불일치 메시지: {missing}; 인덱스·경로와 다른 파일: {identity_errors}")
        if identity_samples:
            print(f"  신원 오류 예시(최대 5개): {identity_samples}")

    # 4. fetch_status 분포
    if status_counts:
        print("  fetch_status 분포:")
        for status, cnt in sorted(status_counts.items()):
            pct = cnt / file_count * 100 if file_count else 0
            icon = "✗" if status in FAILED_FILE_STATUSES else ("✓" if status == "ok" else "⚠")
            print(f"    {icon} {status}: {cnt} ({pct:.1f}%)")

    # 5. 연도별 커버리지
    year_counts = defaultdict(int)
    for code, ids in identities.items():
        year, _ = archive_code_year_month(code)
        year_counts[year] += len(ids)

    if year_counts:
        print("  연도별 메시지 수:")
        for year in sorted(year_counts.keys()):
            bar = '█' * min(year_counts[year] // 50, 30)
            print(f"    {year}: {year_counts[year]:5d} {bar}")

    # 6. 남은 실패. 실패한 메시지는 messages/ 의 파일 자체에 상태가 남으므로 03 --retry-failed 가 다시 받는다.
    if failed_files:
        print(f"  ✗ 남은 실패 {failed_files}개 → 03_crawl_message_detail.py --wg {wg_key} --retry-failed")
    else:
        print("  ✓ 남은 실패 없음")

    return {
        "wg": wg_key,
        "archives": archive_count,
        "indexed": index_count,
        "files": file_count,
        "coverage_pct": round(coverage, 1),
        "status": status_counts,
        "failed": failed_files,
        "input_errors": input_errors,
        "missing": missing,
        "identity_errors": identity_errors,
        "complete": complete,
    }


def main():
    parser = argparse.ArgumentParser(description='ETSI 메일 크롤링 검증')
    parser.add_argument('--wg', default='ALL',
                        help='검증할 WG (예: RAN2, ALL)')
    parser.add_argument("--require-complete", action="store_true",
                        help="인덱스 전체의 수집 완료·파일 신원 일치를 요구")
    args = parser.parse_args()

    if args.wg.upper() == 'ALL':
        targets = list(WG_LIST_NAMES.keys())
    else:
        targets = [w.strip().upper() for w in args.wg.split(',')]

    invalid = [w for w in targets if w not in WG_LIST_NAMES]
    if invalid:
        print(f"✗ 잘못된 WG 이름: {invalid}")
        return 2

    print("=" * 60)
    print("ETSI 이메일 크롤링 검증")
    print("=" * 60)

    results = []
    for wg in targets:
        results.append(verify_wg(wg))

    # 전체 요약
    print(f"\n{'='*60}")
    print("전체 요약")
    print(f"{'='*60}")
    total_files = sum(r["files"] for r in results)
    total_indexed = sum(r["indexed"] for r in results)
    print(f"  총 파일: {total_files} / {total_indexed} ({total_files/total_indexed*100:.1f}%)" if total_indexed else "  데이터 없음")
    for r in results:
        print(f"  {r['wg']}: {r['files']}개 ({r['coverage_pct']}%), 남은 실패 {r['failed']}개")

    failed_wgs = [r["wg"] for r in results if r["failed"] or r["input_errors"]
                  or (args.require_complete and not r["complete"])]
    if failed_wgs:
        print(f"✗ 입력·수집 실패가 있는 WG: {failed_wgs}")
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
