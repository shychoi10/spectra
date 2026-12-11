#!/usr/bin/env python3
"""sweep_new_specs.py — 신규 Spec 카탈로그 후보 조사.

Spec: scripts/common/corpus-collection/docs/specs/release-aware-collection.md.
Ontology: 없음. Cycle: 없음. LLM 호출: 없음.
배경: 수집기와 공통 버전 판정으로 신규 후보를 분류한다.

FTP archive 루트의 전 시리즈 폴더를 열거해 master(spec_master_list.csv)에 없는
spec 폴더를 찾고, 각 폴더의 버전 파일을 검사해 3가지로 분류한다:

  1. NR 버전(letter f 이상) 보유 → **즉시 수집 대상** (master 보강 + collect_release_finals.py)
  2. draft(0.x/1.x)만 보유      → **감시 대상** (Rel-15 이상 버전이 관측되면 1번으로 분류)
  3. pre-NR(letter < f)만 보유  → 무시 (절대 규칙 1)

collect_release_finals.py의 --wg는 디스크에 있는 spec 폴더를 열거한다.
이 도구는 master에 없는 FTP 폴더를 보고하며, master나 spec 폴더를 만들지는 않는다.

사용: python3 sweep_new_specs.py [workers=8]
출력: logs/specs/sweep_new_specs_{YYYYMMDD_HHMMSS}.json + 콘솔 요약
"""
import csv
import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_completeness_all import fetch
from collect_release_finals import NON_VERSION_TOKENS, is_nr_version, write_atomic

WORKSPACE = Path(__file__).resolve().parents[3]
MASTER = WORKSPACE / "data" / "data_raw" / "specs" / "spec_master_list.csv"
LOG_DIR = WORKSPACE / "logs" / "specs"
ARCHIVE = "https://www.3gpp.org/ftp/Specs/archive/"


def classify(spec):
    """spec 폴더의 버전 파일을 보고 (분류, NR버전목록, 전체버전목록) 반환."""
    num = spec.replace(".", "")
    series = spec.split(".")[0]
    html = fetch(f"{ARCHIVE}{series}_series/{spec}/").decode("utf-8", "replace")
    vers = sorted({v.lower() for v in re.findall(rf"{re.escape(num)}-([a-z0-9]{{3}})\.zip", html, re.I)}
                  - NON_VERSION_TOKENS)
    if not vers:
        # SDL-only listings remain observed, while login/error/empty responses do not.
        if re.search(rf'{re.escape(num)}-sdl\.zip', html, re.I):
            return "pre_nr", [], []
        raise ValueError(f'{spec}: 버전 아카이브를 관측하지 못했습니다')
    nr = [v for v in vers if is_nr_version(v)]
    if nr:
        return "collect", nr, vers
    if vers and all(v[0] in "01" for v in vers):
        return "draft_watch", [], vers
    return "pre_nr", [], vers


def main():
    ap = argparse.ArgumentParser(description='master에 없는 FTP spec 폴더 점검')
    ap.add_argument('workers', type=int, nargs='?', default=8)
    args = ap.parse_args()
    if args.workers < 1:
        ap.error('workers는 양수여야 합니다')
    workers = args.workers
    with open(MASTER, encoding='utf-8', newline='') as f:
        master = {r["spec_number"] for r in csv.DictReader(f)}

    root = fetch(ARCHIVE).decode("utf-8", "replace")
    series_list = sorted(set(re.findall(r"(\d{2})_series", root)))
    if not series_list:
        print('FTP archive 응답에서 시리즈 폴더를 찾지 못했습니다', file=sys.stderr)
        return 1
    print(f"master {len(master)} spec, FTP 시리즈 {len(series_list)}개", flush=True)

    unknown, listing_errors = [], []
    for s in series_list:
        try:
            html = fetch(f"{ARCHIVE}{s}_series/").decode("utf-8", "replace")
        except Exception as e:
            listing_errors.append((s, str(e)))  # 예: 13_series 403 (3GPP 측 권한, 알려진 제약)
            print(f"  {s}_series listing 실패: {e}", flush=True)
            continue
        specs = set(re.findall(rf"/({s}\.\d+(?:-\d+)*)/?\"", html)) or set(re.findall(rf">({s}\.\d+(?:-\d+)*)<", html))
        if not specs:
            listing_errors.append((s, '시리즈 응답에서 spec 폴더를 관측하지 못했습니다'))
            continue
        unknown.extend(sorted(x for x in specs if x not in master))

    print(f"master 부재 spec 폴더: {len(unknown)}", flush=True)
    result = {"collect": [], "draft_watch": [], "pre_nr": [], "errors": listing_errors}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(classify, sp): sp for sp in unknown}
        for fu in as_completed(futs):
            sp = futs[fu]
            try:
                kind, nr, vers = fu.result()
            except Exception as e:
                result["errors"].append((sp, str(e)))
                continue
            result[kind].append({"spec": sp, "nr_versions": nr, "all_versions": vers})

    for k in ("collect", "draft_watch", "pre_nr"):
        result[k].sort(key=lambda x: x["spec"])
    ts = time.strftime("%Y%m%d_%H%M%S")
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    out = LOG_DIR / f"sweep_new_specs_{ts}.json"
    write_atomic(out, json.dumps(result, ensure_ascii=False, indent=1).encode('utf-8'))

    print("\n=== sweep 결과 ===")
    print(f"즉시 수집 대상 (NR 버전 보유, master 보강 필요): {len(result['collect'])}")
    for x in result["collect"]:
        print(f"   {x['spec']}: {x['nr_versions']}")
    print(f"감시 대상 (draft만, Rel-15 이상 버전 대기): {len(result['draft_watch'])}")
    for x in result["draft_watch"]:
        print(f"   {x['spec']}: {x['all_versions']}")
    print(f"pre-NR 전용 (무시): {len(result['pre_nr'])}")
    print(f"오류: {len(result['errors'])} {result['errors'] if result['errors'] else ''}")
    print(f"로그: {out}")
    if result["collect"]:
        print("\n→ 수집에는 WG 소유 폴더 확인이 필요합니다: collect_release_finals.py --specs "
              + " ".join(x["spec"] for x in result["collect"]))
    return 1 if result['errors'] else 0


if __name__ == "__main__":
    raise SystemExit(main())
