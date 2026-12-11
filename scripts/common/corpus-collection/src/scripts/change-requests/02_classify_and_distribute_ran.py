#!/usr/bin/env python3
"""02_classify_and_distribute_ran.py — 3GPP Change Request RAN별 분류 및 분배.

배경: 수집 입력이 비어 있으면 분류 완료로 처리하지 않는다.
Spec: scripts/common/corpus-collection/docs/tsg_ran/change-requests.md (실행 순서).
Ontology: 없음. Cycle: 없음. LLM 호출: 없음.
=====================================

통합 크롤링된 portal_data_all_ran.json을 읽어서
각 RAN별로 분류하고 metadata/cr_list.csv 생성

Usage:
    python3 src/scripts/change-requests/02_classify_and_distribute_ran.py

Input:
    data/data_raw/change-requests/portal_data_all_ran.json

Output:
    data/data_raw/change-requests/tsg_ran/RAN{1-5}/{Release}/metadata/cr_list.csv
"""
import json
import csv
import io
import re
import sys
from pathlib import Path
from datetime import datetime
from collections import defaultdict

BASE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'meetings'))
from ran_common import write_text_atomic

TSG_OF = {
    "RAN1": "tsg_ran", "RAN2": "tsg_ran", "RAN3": "tsg_ran", "RAN4": "tsg_ran", "RAN5": "tsg_ran",
    "TSG_RAN": "plenary",
}


# RAN별 스펙 매핑 (Step 3에서 확인한 정확한 목록 + 미수집 스펙 추가)
RAN_SPEC_MAPPING = {
    "RAN2": [
        # Tier 1 (기존)
        "38.300", "38.321", "38.322", "38.323", "38.331",
        # Tier 2/3 (추가)
        "37.324", "38.304", "38.305", "38.306",
        "38.340", "38.355", "38.391"
    ],
    "RAN3": [
        # Tier 1 (기존)
        "38.401", "38.413",
        # Tier 1/2/3 (기존)
        "38.420", "38.421", "38.422", "38.423", "38.424", "38.425",
        "38.460", "38.461", "38.462", "38.463",
        # Tier 3 (추가: F1 series + NRPPa)
        "38.455", "38.470", "38.471", "38.472", "38.473", "38.474"
    ],
    "RAN4": [
        "38.101-1", "38.101-2", "38.101-3", "38.101-4", "38.101-5",
        "38.104"
    ],
    "RAN5": [
        "38.508-1", "38.508-2", "38.509",
        "38.521-1", "38.521-2", "38.521-3", "38.521-4", "38.521-5",
        "38.522",
        "38.523-1", "38.523-2", "38.523-3",
        "38.533", "38.551", "38.561"
    ]
}

# 역방향 매핑 (spec -> RAN)
SPEC_TO_RAN = {}
for ran, specs in RAN_SPEC_MAPPING.items():
    for spec in specs:
        SPEC_TO_RAN[spec] = ran

def load_portal_data(json_path):
    """
    통합 JSON 데이터 로드

    Args:
        json_path: Path to portal_data_all_ran.json

    Returns:
        Dictionary with release data
    """
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)

# wg_tdoc 접두사 → RAN (R5s*/R5w* 는 RAN5 SWG tdoc)
PREFIX_TO_RAN = {"R1": "RAN1", "R2": "RAN2", "R3": "RAN3", "R4": "RAN4", "R5": "RAN5"}

# 스펙 계열(시리즈 둘째 자리) → RAN: wg_tdoc 이 비어있는 행(plenary 직접 CR 등)의 fallback
SERIES_TO_RAN = {"1": "RAN4", "2": "RAN1", "3": "RAN2", "4": "RAN3", "5": "RAN5"}


def resolve_ran(cr):
    """행 1건의 소속 RAN 판별: wg_tdoc 접두사 우선, 다음 명시 스펙 매핑, 다음 계열 규칙."""
    wt = (cr.get('wg_tdoc') or '').strip()
    m = re.match(r'(R[1-5])[-sw]', wt)
    if m:
        return PREFIX_TO_RAN[m.group(1)]
    spec = cr.get('spec_number', '')
    if spec in SPEC_TO_RAN:
        return SPEC_TO_RAN[spec]
    m = re.match(r'3[78]\.(\d)', spec)
    if m:
        return SERIES_TO_RAN.get(m.group(1))
    return None


def classify_crs_by_ran(all_data):
    """
    모든 CR을 RAN별로 분류 (무음 드롭 금지 — 미분류는 unresolved 로 반환)

    Args:
        all_data: Dictionary with release data

    Returns:
        (classified, unresolved): {RAN: {Release: [CRs]}}, [CRs]
    """
    classified = defaultdict(lambda: defaultdict(list))
    unresolved = []

    for release_name, cr_list in all_data.items():
        for cr in cr_list:
            ran = resolve_ran(cr)
            if ran:
                classified[ran][release_name].append(cr)
            else:
                unresolved.append({**cr, '_release_key': release_name})

    return classified, unresolved

def save_to_csv(cr_list, output_path):
    """
    CR 리스트를 CSV로 저장

    Args:
        cr_list: List of CR dictionaries
        output_path: Output CSV file path
    """
    if not cr_list:
        print(f"    ⚠ No data to save for {output_path}")
        return

    fieldnames = [
        'spec_number', 'cr_number', 'revision', 'cr_category',
        'impacted_version', 'target_release', 'title',
        'wg_tdoc', 'wg_tdoc_url', 'wg_status', 'wg_meeting', 'wg_source',
        'tsg_tdoc', 'tsg_tdoc_url', 'tsg_ftp_url', 'tsg_status', 'tsg_meeting', 'tsg_source',
        'new_version', 'work_items', 'remarks'
    ]

    output_path.parent.mkdir(parents=True, exist_ok=True)

    f = io.StringIO(newline='')
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(cr_list)
    write_text_atomic(output_path, f.getvalue())

    print(f"    ✓ Saved {len(cr_list)} CRs to {output_path}")

def main():
    print("="*80)
    print("3GPP Change Request RAN별 분류 및 분배")
    print("="*80)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*80)

    # 1. JSON 데이터 로드
    json_path = BASE / "data/data_raw/change-requests/portal_data_all_ran.json"
    print(f"\n1. Loading portal data from {json_path}...")

    if not json_path.exists():
        print(f"  ✗ Error: {json_path} not found!")
        print("  Please run 01_crawl_portal_ran.py first.")
        return 1

    all_data = load_portal_data(json_path)
    total_crs = sum(len(crs) for crs in all_data.values())
    print(f"  ✓ Loaded {total_crs} CRs from {len(all_data)} releases")
    if not total_crs:
        print("  ✗ 입력 CR이 0건입니다. Portal 수집 결과를 확인하세요.")
        return 1

    # 2. RAN별 분류
    print("\n2. Classifying CRs by RAN...")
    classified, unresolved = classify_crs_by_ran(all_data)

    # 통계 출력
    print("\n  Classification Summary:")
    for ran in sorted(classified.keys()):
        ran_total = sum(len(crs) for crs in classified[ran].values())
        print(f"    {ran}: {ran_total} CRs")

    # 3. RAN별 CSV 저장
    print("\n3. Saving RAN-specific CSV files...")

    for ran in sorted(classified.keys()):
        print(f"\n  {ran}:")
        for release_name in sorted(classified[ran].keys()):
            cr_list = classified[ran][release_name]
            if re.fullmatch(r'Rel-\d+', release_name) is None:
                raise ValueError(f'잘못된 release 경로: {release_name}')
            output_path = BASE / f"data/data_raw/change-requests/{TSG_OF[ran]}/{ran}/{release_name}/metadata/cr_list.csv"
            save_to_csv(cr_list, output_path)

    # 4. 최종 통계
    print("\n" + "="*80)
    print("분류 완료 - 최종 통계")
    print("="*80)

    for ran in sorted(classified.keys()):
        print(f"\n{ran}:")
        for release_name in sorted(classified[ran].keys()):
            cr_count = len(classified[ran][release_name])
            print(f"  {release_name}: {cr_count} CRs")

        ran_total = sum(len(crs) for crs in classified[ran].values())
        print(f"  Total: {ran_total} CRs")

    # 미분류 행 확인 (무음 드롭 금지)
    print("\n" + "="*80)
    print("미분류 행 확인")
    print("="*80)

    total_in = sum(len(crs) for crs in all_data.values())
    total_out = sum(len(crs) for rel_map in classified.values() for crs in rel_map.values())
    print(f"  입력 {total_in} = 분류 {total_out} + 미분류 {len(unresolved)}")
    assert total_in == total_out + len(unresolved), "행 수 보존 실패 — 분류 로직 점검 필요"

    if unresolved:
        print(f"  ⚠ Unresolved rows ({len(unresolved)}):")
        for cr in unresolved[:20]:
            print(f"    - spec={cr.get('spec_number')} wg_tdoc={cr.get('wg_tdoc')} tsg_tdoc={cr.get('tsg_tdoc')} rel={cr.get('_release_key')}")
        report = BASE / f"logs/change-requests/classify_unresolved_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        report.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(report, json.dumps(unresolved, ensure_ascii=False, indent=2))
        print(f"  → 전체 목록 저장: {report}")
    else:
        print("  ✓ 모든 행이 RAN1-5에 분류되었습니다.")

    print("\n" + "="*80)
    print("✓ 분류 완료!")
    print("="*80)
    return 1 if unresolved else 0

if __name__ == "__main__":
    sys.exit(main())
