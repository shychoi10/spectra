#!/usr/bin/env python3
"""
CR 파이프라인 무결성 자동 감사 (코드 강제 — 선언만으로는 재발 방지 불가)
=====================================================================

무음 실패 3종 사고(빈 truth 덮어쓰기·3,000건 캡 절단·분류기 무음 드롭)의
재발을 매주 자동 검출한다. weekly_portal_recrawl.sh 마지막 단계에서 실행.

검사 항목:
  1. 보존(conservation): portal JSON의 NR 행 수 == 디스크 cr_list.csv 행 수 합
     - RAN: resolve_ran(02 분류기 공유)으로 WG 배정 후 (WG, release)별 정확 일치
  2. 3,000건 캡 절단 탐지: JSON 내 스펙별 행 수가 정확히 3,000이면 의심 (패턴 19)
  3. 갱신 시각: cr_list.csv가 Portal JSON보다 60초 넘게 오래되면 실패

Exit code: 0=PASS, 1=FAIL (cron이 기록)
Output: logs/change-requests/pipeline_integrity_{timestamp}.json
"""
import csv
import json
import re
import sys
import importlib.util
from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict

BASE = Path(__file__).resolve().parents[3]
CR_DIR = BASE / 'data/data_raw/change-requests'
SCRIPTS = BASE / 'src/scripts/change-requests'

_REL_RE = re.compile(r'^Rel-(\d+)$')

def is_nr_release(rel):
    """Rel-15 이후 전부 NR 대상 (절대 규칙 1). 상한 하드코딩 금지 — Rel-21+ 자동 포함."""
    m = _REL_RE.match(rel or '')
    return bool(m) and int(m.group(1)) >= 15


def load_module(filename, name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cr_list_counts(tsg, wg):
    """디스크 cr_list.csv의 release별 행 수 (release 디렉토리는 동적 발견)"""
    counts = {}
    root = CR_DIR / tsg / wg
    if not root.exists():
        return counts
    for p in sorted(root.glob('Rel-*/metadata/cr_list.csv')):
        rel = p.parts[-3]
        if not is_nr_release(rel):
            continue
        with open(p, encoding='utf-8') as f:
            counts[rel] = sum(1 for _ in csv.DictReader(f))
    return counts


def check_conservation(failures):
    """portal JSON → 분류 재계산 → 디스크 cr_list와 (WG, release)별 정확 일치 검증"""
    report = {}

    # --- RAN ---
    mod_ran = load_module('02_classify_and_distribute_ran.py', 'classify02')
    with open(CR_DIR / 'portal_data_all_ran.json') as f:
        ran = json.load(f)
    expected = defaultdict(Counter)
    unresolved = 0
    for rel, items in ran.items():
        if not is_nr_release(rel):
            continue
        for it in items:
            wg = mod_ran.resolve_ran(it)
            if wg is None:
                unresolved += 1
                continue
            expected[wg][rel] += 1
    if not sum(sum(counts.values()) for counts in expected.values()) and not unresolved:
        failures.append('RAN NR 원본 CR이 0건입니다. 수집 입력을 확인하세요')
    if unresolved:
        failures.append(f'RAN 소속을 확인하지 못한 원본 CR {unresolved}건')
    report['ran_unresolved'] = unresolved
    for wg in ['RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5']:
        actual = cr_list_counts('tsg_ran', wg)
        if dict(expected[wg]) != actual:
            failures.append(f"RAN 보존 위반 [{wg}]: JSON 기대 {dict(expected[wg])} != cr_list {actual}")
        report[f'{wg}_expected'] = sum(expected[wg].values())
        report[f'{wg}_cr_list'] = sum(actual.values())

    return report


def check_3000_cap(failures):
    """스펙별 행 수 정확히 3,000 = 포탈 페이지 캡 절단 의심 (검증 패턴 19)"""
    suspects = {}
    for tag in ('ran',):
        with open(CR_DIR / f'portal_data_all_{tag}.json') as f:
            data = json.load(f)
        per_spec = Counter()
        for _, items in data.items():
            for it in items:
                per_spec[it.get('spec_number', '?')] += 1
        hit = {s: n for s, n in per_spec.items() if n == 3000}
        if hit:
            suspects[tag] = hit
            failures.append(f"3,000건 캡 절단 의심 [{tag}]: {hit} — 01 크롤러 --spec 재크롤 필요")
    return suspects


def check_freshness(failures):
    """Portal JSON보다 60초 넘게 오래된 분류 CSV를 찾아 실패 목록에 추가한다."""
    stale = []
    for tag, tsg, wgs in (('ran', 'tsg_ran', ['RAN1','RAN2','RAN3','RAN4','RAN5']),):
        json_mtime = (CR_DIR / f'portal_data_all_{tag}.json').stat().st_mtime
        for wg in wgs:
            for p in (CR_DIR / tsg / wg).glob('Rel-*/metadata/cr_list.csv'):
                if p.stat().st_mtime < json_mtime - 60:
                    stale.append(str(p.relative_to(BASE)))
    if stale:
        failures.append(f"stale cr_list {len(stale)}개 (portal JSON보다 오래됨): {stale[:5]} ...")
    return stale


def main():
    print("=" * 80)
    print("CR 파이프라인 무결성 감사")
    print(f"Time: {datetime.now()}")
    print("=" * 80)

    failures = []
    conservation = check_conservation(failures)
    caps = check_3000_cap(failures)
    stale = check_freshness(failures)

    verdict = 'FAIL' if failures else 'PASS'
    out = BASE / f'logs/change-requests/pipeline_integrity_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        json.dump({'verified_at': datetime.now().isoformat(), 'verdict': verdict,
                   'failures': failures, 'conservation': conservation,
                   'cap_3000_suspects': caps, 'stale_cr_lists': stale},
                  f, indent=2, ensure_ascii=False)

    print("\n보존 요약: " + ", ".join(
        f"{k.replace('_cr_list','')}={v}" for k, v in conservation.items() if k.endswith('_cr_list')))
    print(f"RAN 미분류(plenary 직접 CR): {conservation.get('ran_unresolved', 0)}")
    if failures:
        print(f"\n✗ FAIL ({len(failures)}건):")
        for msg in failures:
            print(f"  - {msg}")
    else:
        print("\n✓ PASS — 보존·캡·신선도 전 항목 정상")
    print(f"리포트: {out}")
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
