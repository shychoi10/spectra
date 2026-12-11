#!/usr/bin/env python3
"""중첩 ZIP 파일 안전 삭제 스크립트 (검증된 파일만)"""

from pathlib import Path
from tqdm import tqdm
import argparse
from nested_zip_verification import verify_extracted_zip

WORKSPACE_ROOT = Path(__file__).resolve().parents[3]

def delete_extracted_nested_zips(dry_run=True, yes=False):
    """모든 멤버의 추출 바이트가 일치하는 ZIP 파일만 삭제"""

    extracted_dir = WORKSPACE_ROOT / "data/data_extracted"
    zip_files = list(extracted_dir.rglob("*.zip"))

    print(f"총 {len(zip_files):,}개의 ZIP 파일 검사 중...\n")

    safe_to_delete = []
    keep_files = []

    for zip_path in tqdm(zip_files, desc="분류 중"):
        verified, reason = verify_extracted_zip(zip_path)
        if verified:
            safe_to_delete.append(zip_path)
        else:
            keep_files.append(zip_path)

    print(f"\n{'='*70}")
    print("분류 결과:")
    print(f"  🗑️  삭제 대상: {len(safe_to_delete):,}개 (전체 멤버 바이트 일치)")
    print(f"  🔒 보존 대상: {len(keep_files):,}개 (데이터 파일)")
    print(f"{'='*70}\n")

    # 용량 계산
    delete_size = sum(z.stat().st_size for z in safe_to_delete)
    keep_size = sum(z.stat().st_size for z in keep_files)

    print(f"💾 삭제 시 절약 공간: {delete_size / 1024 / 1024:.1f} MB")
    print(f"🔒 보존할 데이터: {keep_size / 1024 / 1024:.1f} MB\n")

    if dry_run:
        print("⚠️ DRY RUN 모드 - 실제로 삭제하지 않습니다.")
        print("   실제 삭제하려면: python3 delete_extracted_nested_zips.py --execute --yes\n")

        # 샘플 출력
        if safe_to_delete:
            print("삭제될 파일 샘플 (처음 10개):")
            for z in safe_to_delete[:10]:
                rel_path = z.relative_to(extracted_dir)
                size_kb = z.stat().st_size / 1024
                print(f"  - {rel_path} ({size_kb:.1f} KB)")

        if keep_files:
            print("\n보존될 파일 샘플 (처음 10개):")
            for z in keep_files[:10]:
                rel_path = z.relative_to(extracted_dir)
                size_kb = z.stat().st_size / 1024
                print(f"  - {rel_path} ({size_kb:.1f} KB)")
        return 0
    else:
        print("🚨 실제 삭제를 시작합니다...")

        if not yes:
            print(f"\n⚠️  {len(safe_to_delete):,}개 파일을 삭제합니다.")
            print("   확인 없이 삭제하려면: --yes 플래그를 사용하세요.")
            return 2

        deleted = 0
        deleted_size = 0
        failed = False
        for zip_path in tqdm(safe_to_delete, desc="삭제 중"):
            try:
                verified, reason = verify_extracted_zip(zip_path)
                if not verified:
                    print(f'보존: {zip_path}: {reason}')
                    failed = True
                    continue
                size = zip_path.stat().st_size
                zip_path.unlink()
                deleted += 1
                deleted_size += size
            except Exception as e:
                failed = True
                print(f"\n❌ 삭제 실패: {zip_path}")
                print(f"   에러: {e}")

        print(f"\n✅ {deleted:,}개 파일 삭제 완료!")
        print(f"💾 절약된 공간: {deleted_size / 1024 / 1024:.1f} MB")
        return 1 if failed else 0

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="중첩 ZIP 파일 안전 삭제")
    parser.add_argument("--execute", action="store_true", help="실제로 파일 삭제")
    parser.add_argument("--yes", action="store_true", help="확인 없이 삭제")
    args = parser.parse_args()

    raise SystemExit(delete_extracted_nested_zips(dry_run=not args.execute, yes=args.yes))
