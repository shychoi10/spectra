#!/usr/bin/env python3
"""
Phase-6 Level 1: 데이터 무결성 검증
- chunks.json 필수 필드 존재 확인
- chunkId 유일성 검증
- 토큰 범위 검증
- Figure/Table 파일 참조 검증
- 종합 판정: 검사 하나라도 실패하거나, 읽거나 검사하지 못한 문서가 있거나, 검증 대상이 0건이면
  FAIL 이고 종료 코드 1

사용법:
    python 01_validate_data_integrity.py [--wg RAN1]
"""

import json
import sys
import argparse
from pathlib import Path
from collections import defaultdict
from datetime import datetime
import time


# =============================================================================
# 설정
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_json_atomic

LOG_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal"
DEFAULT_WG = "RAN1"


def get_parsed_base(wg: str) -> Path:
    return PROJECT_ROOT / "vectordb" / "parsed" / "tdocs" / wg

MIN_TOKENS = 100
MAX_TOKENS = 2000


# =============================================================================
# 검증 함수
# =============================================================================

def validate_required_fields(data: dict, tdoc_number: str) -> list[str]:
    """필수 필드 존재 확인"""
    issues = []

    # 루트 레벨 필드
    required_root = ['tdocNumber', 'meetingId', 'metadata', 'chunks']
    for field in required_root:
        if field not in data:
            issues.append(f"missing_root_field:{field}")

    # 메타데이터 필드
    meta = data.get('metadata', {})
    required_meta = ['tdocNumber', 'meetingId', 'source', 'type', 'agendaItem', 'title']
    for field in required_meta:
        if field not in meta:
            issues.append(f"missing_meta_field:{field}")

    # 청크 필드
    for i, chunk in enumerate(data.get('chunks', [])):
        required_chunk = ['chunkIndex', 'sectionTitle', 'content', 'tokenCount', 'chunkId']
        for field in required_chunk:
            if field not in chunk:
                issues.append(f"missing_chunk_field:{field}:chunk_{i}")
        if 'chunkId' in chunk and (not isinstance(chunk['chunkId'], str) or not chunk['chunkId'].strip()):
            issues.append(f"invalid_chunk_id:chunk_{i}")
        for field in ('chunkIndex', 'tokenCount'):
            if field in chunk:
                value = chunk[field]
                minimum = 1 if field == 'chunkIndex' else 0
                if type(value) is not int or value < minimum:
                    issues.append(f"invalid_chunk_field:{field}:chunk_{i}")

    return issues


def validate_chunk_ids(all_chunk_ids: list[str]) -> dict:
    """chunkId 유일성 검증"""
    from collections import Counter
    counts = Counter(all_chunk_ids)
    duplicates = {k: v for k, v in counts.items() if v > 1}
    return duplicates


def validate_token_range(chunks: list[dict]) -> dict:
    """토큰 범위 검증"""
    stats = {
        'total': len(chunks),
        'undersized': 0,
        'oversized': 0,
        'empty': 0,
        'valid': 0
    }

    for chunk in chunks:
        tokens = chunk.get('tokenCount', 0)
        if tokens == 0 or not chunk.get('content', '').strip():
            stats['empty'] += 1
        elif tokens < MIN_TOKENS:
            stats['undersized'] += 1
        elif tokens > MAX_TOKENS:
            stats['oversized'] += 1
        else:
            stats['valid'] += 1

    return stats


def _existing_reference(base: Path, relative_path: str) -> bool:
    """색인이 가리키는 추출 폴더 안의 실제 파일을 확인한다."""
    try:
        path = base / relative_path
        path.resolve().relative_to(base.resolve())
        return path.is_file()
    except (OSError, TypeError, ValueError):
        return False


def validate_file_references(tdoc_dir: Path) -> tuple[dict, list[str]]:
    """Figure/Table 파일 참조 검증

    index.json 에 오른 항목마다 실제 파일이 있는지 센다. filePath 가 빈 figure 도 파일이 없는
    항목이라 분모(figures_total)에 남는다. index.json 을 읽지 못하면 그 문서의 참조를 검증하지
    못한 것이므로 오류 목록으로 돌려주고, 호출자가 종합 판정에서 실패로 센다.
    """
    stats = {
        'figures_total': 0,
        'figures_with_filepath': 0,
        'figures_found': 0,
        'figure_more_total': 0,
        'figure_more_found': 0,
        'tables_total': 0,
        'tables_found': 0
    }
    errors = []

    # Figures
    figures_index = tdoc_dir / 'figures' / 'index.json'
    if figures_index.exists():
        try:
            with open(figures_index) as f:
                fig_data = json.load(f)
            figures = fig_data.get('figures', [])
            stats['figures_total'] = len(figures)
            for fig in figures:
                # Spec §3.6: filePath (하위호환: image_file fallback)
                file_path = fig.get('filePath', fig.get('image_file', ''))
                if file_path:
                    stats['figures_with_filepath'] += 1
                    if _existing_reference(tdoc_dir / 'figures', file_path):
                        stats['figures_found'] += 1
                # 그림 부품을 둘 이상 그리는 단위의 둘째부터 파일(Spec §3.6 moreFilePaths)도 모두 있어야 한다.
                for more in fig.get('moreFilePaths', []):
                    stats['figure_more_total'] += 1
                    if _existing_reference(tdoc_dir / 'figures', more):
                        stats['figure_more_found'] += 1
        except (OSError, ValueError, AttributeError, TypeError) as e:
            # 읽기·구조 오류를 건너뛰면 검증하지 못한 문서가 통과로 읽힌다. 기록해서 돌려준다.
            errors.append(f"figures/index.json: {type(e).__name__}: {e}")

    # Tables
    tables_index = tdoc_dir / 'tables' / 'index.json'
    if tables_index.exists():
        try:
            with open(tables_index) as f:
                tbl_data = json.load(f)
            tables = tbl_data.get('tables', [])
            stats['tables_total'] = len(tables)
            for tbl in tables:
                file_path = tbl.get('filePath', tbl.get('html_file', ''))  # Spec §3.6: filePath (하위호환: html_file fallback)
                if file_path:
                    if _existing_reference(tdoc_dir / 'tables', file_path):
                        stats['tables_found'] += 1
        except (OSError, ValueError, AttributeError, TypeError) as e:
            # figures 와 같은 이유로 기록해서 돌려준다
            errors.append(f"tables/index.json: {type(e).__name__}: {e}")

    return stats, errors


# =============================================================================
# 메인 검증
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Phase-6 Level 1: 데이터 무결성 검증")
    parser.add_argument("--wg", type=str, default=DEFAULT_WG, help=f"Working Group (기본: {DEFAULT_WG})")
    args = parser.parse_args()

    wg = args.wg
    PARSED_BASE = get_parsed_base(wg)

    print("=" * 70)
    print(f"Phase-6 Level 1: 데이터 무결성 검증 [WG: {wg}]")
    print("=" * 70)
    print(f"대상: {PARSED_BASE}")
    print("=" * 70)

    start_time = time.time()

    # 전체 통계
    total_docs = 0
    total_chunks = 0
    all_chunk_ids = []

    # 검증 결과
    field_issues = defaultdict(int)
    token_stats = {'total': 0, 'undersized': 0, 'oversized': 0, 'empty': 0, 'valid': 0}
    file_stats = {'figures_total': 0, 'figures_with_filepath': 0, 'figures_found': 0,
                  'figure_more_total': 0, 'figure_more_found': 0, 'tables_total': 0, 'tables_found': 0}
    docs_with_issues = []
    # 읽거나 검사하지 못한 문서·파일. 검증하지 못한 것이므로 종합 판정에서 실패로 센다.
    read_errors = []

    print("\n[1] 파일 검증 중...")

    for meeting_dir in sorted(PARSED_BASE.iterdir()):
        if not meeting_dir.is_dir() or not meeting_dir.name.startswith(f"{wg}#"):
            continue

        for tdoc_dir in meeting_dir.iterdir():
            if not tdoc_dir.is_dir():
                continue

            chunks_file = tdoc_dir / 'chunks.json'
            total_docs += 1
            tdoc_number = tdoc_dir.name
            if not chunks_file.is_file():
                read_errors.append(f"{meeting_dir.name}/{tdoc_number}: chunks.json 파일 없음")
                continue

            try:
                with open(chunks_file) as f:
                    data = json.load(f)

                # 1. 필수 필드 검증
                issues = validate_required_fields(data, tdoc_number)
                for issue in issues:
                    field_issues[issue] += 1
                if issues:
                    docs_with_issues.append({'tdoc': tdoc_number, 'issues': issues})

                # 2. chunkId 수집
                chunks = data.get('chunks', [])
                total_chunks += len(chunks)
                for chunk in chunks:
                    chunk_id = chunk.get('chunkId')
                    # 형식 오류는 필수 필드 검사에 남기고 유효한 문자열만 중복 집계한다.
                    if isinstance(chunk_id, str) and chunk_id.strip():
                        all_chunk_ids.append(chunk_id)

                # 3. 토큰 범위 검증
                t_stats = validate_token_range(chunks)
                for k in token_stats:
                    token_stats[k] += t_stats[k]

                # 4. 파일 참조 검증
                f_stats, f_errors = validate_file_references(tdoc_dir)
                for k in file_stats:
                    file_stats[k] += f_stats[k]
                for err in f_errors:
                    read_errors.append(f"{meeting_dir.name}/{tdoc_number}/{err}")

            except Exception as e:
                # 기록만 하고 넘기면 판정에 닿지 않는다. read_errors 로 세어 종합 판정을 FAIL 로 만든다.
                # chunks.json 읽기·파싱뿐 아니라 위 검사 함수에서 난 예외도 여기로 온다
                read_errors.append(f"{meeting_dir.name}/{tdoc_number}: {type(e).__name__}: {e}")

    # chunkId 중복 검증
    print("\n[2] chunkId 유일성 검증...")
    duplicate_ids = validate_chunk_ids(all_chunk_ids)

    elapsed = time.time() - start_time

    # 결과 출력
    print("\n" + "=" * 70)
    print("검증 결과")
    print("=" * 70)

    print("\n### 기본 통계")
    print(f"- 총 문서: {total_docs:,}")
    print(f"- 총 청크: {total_chunks:,}")
    print(f"- 소요 시간: {elapsed:.1f}초")
    # 검사한 문서나 청크가 0건이면 아래 검사가 전부 공허하게 통과하므로 실패로 센다
    empty_population = total_docs == 0 or total_chunks == 0
    if empty_population:
        print("  ❌ FAIL - 검증 대상 문서 또는 청크가 0건")

    print("\n### 0. 읽기·검사 오류")
    if read_errors:
        print(f"  ❌ FAIL - 읽거나 검사하지 못한 문서·파일: {len(read_errors):,}건")
        for err in read_errors[:10]:
            print(f"    - {err}")
    else:
        print("  ✅ PASS - 읽기 오류 없음")

    print("\n### 1. 필수 필드 검증")
    if field_issues:
        print(f"  ❌ 이슈 있는 문서: {len(docs_with_issues)}")
        for issue, count in sorted(field_issues.items(), key=lambda x: -x[1])[:10]:
            print(f"    - {issue}: {count}건")
    else:
        print("  ✅ PASS - 모든 필수 필드 존재")

    print("\n### 2. chunkId 유일성 검증")
    if duplicate_ids:
        print(f"  ❌ 중복 chunkId: {len(duplicate_ids)}개")
        for cid, count in list(duplicate_ids.items())[:5]:
            print(f"    - {cid}: {count}번 중복")
    else:
        print(f"  ✅ PASS - 모든 chunkId 유일 ({len(all_chunk_ids):,}개)")

    print("\n### 3. 토큰 범위 검증")
    valid_pct = 100 * token_stats['valid'] / token_stats['total'] if token_stats['total'] > 0 else 0
    undersized_pct = 100 * token_stats['undersized'] / token_stats['total'] if token_stats['total'] > 0 else 0
    oversized_pct = 100 * token_stats['oversized'] / token_stats['total'] if token_stats['total'] > 0 else 0
    empty_pct = 100 * token_stats['empty'] / token_stats['total'] if token_stats['total'] > 0 else 0

    # 종합 판정에 들어가는 검사이므로 기준을 넘으면 WARN 이 아니라 FAIL 로 찍는다
    if token_stats["empty"] == 0 and undersized_pct < 5 and oversized_pct < 5:
        print(f"  ✅ PASS - 유효 청크 {valid_pct:.1f}%")
    else:
        print(f"  ❌ FAIL - 유효 청크 {valid_pct:.1f}%")
    print(f"    - 정상 (100-2000): {token_stats['valid']:,} ({valid_pct:.1f}%)")
    print(f"    - Undersized (<100): {token_stats['undersized']:,} ({undersized_pct:.2f}%)")
    print(f"    - Oversized (>2000): {token_stats['oversized']:,} ({oversized_pct:.2f}%)")
    print(f"    - Empty (0): {token_stats['empty']:,} ({empty_pct:.2f}%)")

    print("\n### 4. 파일 참조 검증")
    fig_total = file_stats['figures_total']
    fig_with_fp = file_stats['figures_with_filepath']
    # 판정의 분모는 index.json 에 오른 figure 전체다. filePath 가 빈 항목(캡션만 있는 항목 포함)도
    # 파일이 없는 항목이므로 분모에서 빼지 않는다. 빼면 이미지 추출 실패가 통과로 읽힌다.
    fig_found_pct = 100 * file_stats['figures_found'] / fig_total if fig_total > 0 else 100
    tbl_found_pct = 100 * file_stats['tables_found'] / file_stats['tables_total'] if file_stats['tables_total'] > 0 else 100

    # filePath · moreFilePaths 가 가리키는 파일은 04 가 색인과 같은 걸음에 쓰므로 하나라도 없으면 쓰기가 깨진 것이다.
    # filePath 가 빈 항목은 담을 내용이 원본에 없는 그림(외부 연결 · 관계 대상이 없는 그림)이라 위 비율로만 센다.
    fp_missing = fig_with_fp - file_stats['figures_found']
    more_missing = file_stats['figure_more_total'] - file_stats['figure_more_found']
    if fig_found_pct >= 95 and tbl_found_pct >= 95 and not fp_missing and not more_missing:
        print("  ✅ PASS")
    else:
        print("  ❌ FAIL")
    print(f"    - Figure: {file_stats['figures_found']:,}/{fig_total:,} ({fig_found_pct:.1f}%)")
    print(f"      - filePath 없음: {fig_total - fig_with_fp:,}")
    print(f"      - filePath 있으나 파일 없음: {fp_missing:,}")
    print(f"      - moreFilePaths: {file_stats['figure_more_found']:,}/{file_stats['figure_more_total']:,} (없음 {more_missing:,})")
    print(f"    - Table: {file_stats['tables_found']:,}/{file_stats['tables_total']:,} ({tbl_found_pct:.1f}%)")

    # 종합 판정. 검사 하나라도 실패하면 FAIL 이고 종료 코드 1 이다.
    # 실패를 "PASS (경미한 이슈)"로 찍으면 파이프라인에서 깨진 단계가 통과로 읽힌다.
    print("\n" + "=" * 70)
    checks = {
        '검증 대상': not empty_population,
        '읽기·검사 오류': not read_errors,
        '필수 필드': not field_issues,
        'chunkId 유일성': not duplicate_ids,
        '토큰 범위': token_stats["empty"] == 0 and undersized_pct < 5 and oversized_pct < 5,
        '파일 참조': fig_found_pct >= 95 and tbl_found_pct >= 95 and not fp_missing and not more_missing,
    }
    failed_checks = [name for name, ok in checks.items() if not ok]
    all_pass = not failed_checks
    if all_pass:
        print("종합 판정: ✅ PASS")
    else:
        print(f"종합 판정: ❌ FAIL (실패한 검사: {', '.join(failed_checks)})")
    print("=" * 70)

    # 결과 저장
    log_dir = LOG_DIR / args.wg / "phase-6"
    log_dir.mkdir(parents=True, exist_ok=True)
    report_file = log_dir / f"level1_integrity_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

    write_json_atomic(report_file, {
        'timestamp': datetime.now().isoformat(),
        'summary': {
            'total_docs': total_docs,
            'total_chunks': total_chunks,
            'elapsed_seconds': elapsed,
            'all_pass': all_pass,
            'failed_checks': failed_checks
        },
        'read_errors': read_errors,
        'field_validation': {
            'issues': dict(field_issues),
            'docs_with_issues': len(docs_with_issues)
        },
        'chunkid_validation': {
            'total_chunk_ids': len(all_chunk_ids),
            'duplicate_count': len(duplicate_ids)
        },
        'token_validation': token_stats,
        'file_reference_validation': file_stats
    })

    print(f"\n리포트 저장: {report_file}")

    # 판정이 종료 코드에 실려야 run_pipeline.sh 의 set -e · pipefail 이 실패를 멈춤으로 받는다
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
