#!/usr/bin/env python3
"""
ETSI 메일 크롤링 결과 검증

수집 완료 후 데이터 무결성 확인:
- 아카이브 수, 메시지 인덱스 수, 실제 파일 수 비교
- 연도별 커버리지 리포트
- 실패 메시지 통계

남은 수집 실패·손상 파일은 종료 코드 1, 잘못된 WG는 2로 전달합니다.
인덱스 대비 파일 수는 선택한 수집 진행 상황으로 보고하며 완료 판정과 구분합니다.

Usage:
    python3 src/scripts/emails/04_verify.py --wg RAN2
    python3 src/scripts/emails/04_verify.py --wg ALL
"""

import json
import argparse
from collections import defaultdict

# 경로 헬퍼·WG 목록은 common.py가 단일 출처 (RAN·plenary)
from common import (WG_LIST_NAMES, data_raw_path, log_path,
                    FAILED_FILE_STATUSES, message_file_status, write_atomic)


def count_jsonl(path):
    if not path.exists():
        return 0
    count = 0
    with open(path, encoding='utf-8') as f:
        for line in f:
            if line.strip():
                count += 1
    return count


def verify_wg(wg_key):
    """특정 WG 검증 리포트 생성"""
    data_dir = data_raw_path("emails", wg_key)
    log_dir = log_path("emails", wg_key)

    archives_path = data_dir / "archives.jsonl"
    index_path = data_dir / "message_index.jsonl"
    messages_dir = data_dir / "messages"

    print(f"\n{'='*60}")
    print(f"[{wg_key}] 검증 리포트")
    print(f"{'='*60}")

    # 1. 아카이브 수
    archive_count = count_jsonl(archives_path)
    print(f"  아카이브 수: {archive_count}")

    # 2. 메시지 인덱스 수
    index_count = count_jsonl(index_path)
    print(f"  메시지 인덱스: {index_count}")

    # 3. 실제 파일 수
    file_count = 0
    status_counts = defaultdict(int)
    failed_records = []
    if messages_dir.exists():
        for f in messages_dir.rglob("*.json"):
            file_count += 1
            status = message_file_status(f)
            status_counts[status] += 1
            if status in FAILED_FILE_STATUSES:
                failed_records.append({"path": str(f.relative_to(data_dir)), "fetch_status": status})

    coverage = file_count / index_count * 100 if index_count else 0
    file_ok = file_count >= index_count
    print(f"  실제 파일 수: {file_count} / {index_count} ({coverage:.1f}%) {'✓' if file_ok else '⚠'}")

    # 4. fetch_status 분포
    if status_counts:
        print("  fetch_status 분포:")
        for status, cnt in sorted(status_counts.items()):
            pct = cnt / file_count * 100 if file_count else 0
            icon = "✓" if status == "ok" else "⚠"
            print(f"    {icon} {status}: {cnt} ({pct:.1f}%)")

    # 5. 연도별 커버리지
    year_counts = defaultdict(int)
    if index_path.exists():
        with open(index_path, encoding='utf-8') as f:
            for line in f:
                try:
                    rec = json.loads(line.strip())
                    code = rec.get("archive_code", "")
                    if len(code) >= 4:
                        yy = int(code[:2])
                        year = 2000 + yy if yy <= 99 else yy
                        year_counts[year] += 1
                except Exception:
                    pass

    if year_counts:
        print("  연도별 메시지 수:")
        for year in sorted(year_counts.keys()):
            bar = '█' * min(year_counts[year] // 50, 30)
            print(f"    {year}: {year_counts[year]:5d} {bar}")

    # 분류한 상태와 같은 관측으로 실패 목록을 발행한다. 손상 파일도 경로를 남긴다.
    failed_files = len(failed_records)
    failed_path = log_dir / "04_verify_failed.jsonl"
    if failed_files or failed_path.exists():
        write_atomic(failed_path, ''.join(json.dumps(record, ensure_ascii=False) + '\n'
                                         for record in failed_records))
    if failed_files:
        print(f"  ✗ 실패 목록: {failed_path} ({failed_files}개)")

    return {
        "wg": wg_key,
        "archives": archive_count,
        "indexed": index_count,
        "files": file_count,
        "coverage_pct": round(coverage, 1),
        "status": status_counts,
        "failed": failed_files,
    }


def main():
    parser = argparse.ArgumentParser(description='ETSI 메일 크롤링 검증')
    parser.add_argument('--wg', default='ALL',
                        help='검증할 WG (예: RAN2, ALL)')
    args = parser.parse_args()

    if args.wg.upper() == 'ALL':
        targets = list(WG_LIST_NAMES.keys())
    else:
        targets = [w.strip().upper() for w in args.wg.split(',')]

    invalid = [wg for wg in targets if wg not in WG_LIST_NAMES]
    if invalid:
        parser.error(f"잘못된 WG 이름: {invalid}")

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
        print(f"  {r['wg']}: {r['files']}개 ({r['coverage_pct']}%)")

    return 1 if any(r["failed"] for r in results) else 0


if __name__ == '__main__':
    raise SystemExit(main())
