#!/usr/bin/env python3
"""
캐시 동기화 검증 스크립트
- cq_test_dataset.json (Single Source of Truth)과 cq_cypher_results.json (캐시) 비교
- Phase-1~5 전체 검증 (Phase-6 제외)
- 불일치 발견 시 경고 출력
- dataset_hash 검증 (캐시 버전 관리)

축 레지스트리에 등록된 TSG별 `logs/tsg/{TSG}/formal/{WG}/phase-{N}/` 경로에서
검사 대상을 찾는다. 실제 Phase 디렉터리가 있는 WG만 검사하며, 대상이 0건이면
종료 코드 2를 반환한다. 데이터셋이나 캐시가 없는 경우는 결과에 별도로 표시한다.

Usage:
    python3 scripts/common/llm_quality/validate_cache_sync.py
    python3 scripts/common/llm_quality/validate_cache_sync.py --phase 1
    python3 scripts/common/llm_quality/validate_cache_sync.py --wg RAN1
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

# 같은 디렉터리의 모듈을 직접 실행할 때도 찾을 수 있도록 경로를 추가한다.
_script_dir = Path(__file__).parent
sys.path.insert(0, str(_script_dir))

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

PHASES = [1, 2, 3, 4, 5]  # Phase-6 제외
LOGS_ROOTS = [axis.tree_path("logs", tsg=tsg, track="formal", root=PROJECT_ROOT)
              for tsg in axis.VALID_TSGS]


def roots_desc() -> str:
    """검사 대상 루트 경로를 프로젝트 상대 경로로 이어 반환한다."""
    return " · ".join(str(r.relative_to(PROJECT_ROOT)) for r in LOGS_ROOTS)


def wg_dirs() -> dict[str, Path]:
    """모든 검사 루트에서 실제 WG 디렉터리를 찾아 이름별 경로를 반환한다."""
    found: dict[str, Path] = {}
    for root in LOGS_ROOTS:
        if not root.is_dir():
            continue
        for p in sorted(root.iterdir()):
            if p.is_dir():
                found.setdefault(p.name, p)
    return found


def discover_wgs() -> list[str]:
    """검사 루트에 존재하는 WG 이름을 정렬해 반환한다."""
    return sorted(wg_dirs())


def discover_targets(wgs: list[str], phases: list[int]) -> list[tuple[str, int]]:
    """검증할 (WG, phase) 조합 — phase 디렉토리가 실재하는 것만.

    WG 가 해당 Phase 를 아예 수행하지 않으면 디렉토리 자체가 없다. 그건 캐시
    동기화 결함이 아니라 그 WG 의 범위 밖이므로 대상에서 제외한다. 디렉토리는
    있는데 dataset 이 없는 경우는 NO_DATASET 으로 그대로 보고된다.
    """
    index = wg_dirs()
    return [
        (wg, phase)
        for wg in wgs
        for phase in phases
        if wg in index and (index[wg] / f"phase-{phase}").is_dir()
    ]


def load_json(path: Path) -> dict | None:
    """JSON 파일 로드, 없으면 None 반환."""
    if not path.exists():
        return None
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def validate_phase(wg: str, phase: int) -> dict:
    """단일 WG × Phase 캐시 동기화 검증."""
    phase_dir = wg_dirs()[wg] / f"phase-{phase}"
    dataset_path = phase_dir / "cq_test_dataset.json"
    cache_path = phase_dir / "cq_cypher_results.json"

    result = {
        "wg": wg,
        "phase": phase,
        "dataset_exists": dataset_path.exists(),
        "cache_exists": cache_path.exists(),
        "total_cqs": 0,
        "matched": 0,
        "mismatched": [],
        "missing_in_cache": [],
        "unverified": {"question": 0, "query": 0},  # 캐시에 필드 부재 → 비교 불가
        "hash_status": "UNKNOWN",  # 해시 검증 결과
        "status": "UNKNOWN"
    }

    # 파일 존재 확인
    if not result["dataset_exists"]:
        result["status"] = "NO_DATASET"
        return result

    try:
        dataset_content = dataset_path.read_text(encoding='utf-8')
        dataset = json.loads(dataset_content)
    except (OSError, ValueError) as exc:
        result.update(status="LOAD_ERROR", error=str(exc))
        return result
    if not isinstance(dataset, dict) or not isinstance(dataset.get("questions"), list) or not dataset['questions']:
        result.update(status="LOAD_ERROR", error="questions must be a nonempty array")
        return result
    result["total_cqs"] = len(dataset["questions"])

    if not result["cache_exists"]:
        result["status"] = "NO_CACHE"
        return result

    # 데이터 로드
    try:
        cache = load_json(cache_path)
    except (OSError, ValueError) as exc:
        result.update(status="LOAD_ERROR", error=str(exc))
        return result

    if not isinstance(cache, dict) or not isinstance(cache.get('results'), list) or not isinstance(cache.get('metadata'), dict):
        result.update(status="LOAD_ERROR", error="cache requires results array and metadata object")
        return result

    # 해시 검증
    cache_hash = cache['metadata'].get('dataset_hash')
    current_hash = hashlib.sha256(dataset_content.encode('utf-8')).hexdigest()[:16]
    hash_valid = cache_hash == current_hash
    hash_msg = 'MATCH' if hash_valid else 'NO_HASH' if not cache_hash else 'MISMATCH'
    result["hash_status"] = hash_msg

    # CQ 목록 추출
    dataset_questions = dataset.get("questions", [])
    cache_results = cache.get("results", [])

    result["total_cqs"] = len(dataset_questions)

    # 캐시를 ID로 인덱싱
    def index_rows(rows, fields):
        indexed = {}
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError('CQ rows must be objects')
            key = row.get('id')
            if isinstance(key, bool) or not isinstance(key, (str, int)) or key == '' or key in indexed:
                raise ValueError('CQ IDs must be nonempty, unique strings or integers')
            if any(field in row and not isinstance(row[field], str) for field in fields):
                raise ValueError('CQ question/query fields must be strings')
            indexed[key] = row
        return indexed

    try:
        dataset_by_id = index_rows(dataset_questions, ('question', 'cypher'))
        cache_by_id = index_rows(cache_results, ('question', 'query'))
    except ValueError as exc:
        result.update(status='LOAD_ERROR', error=str(exc))
        return result
    extra_ids = set(cache_by_id) - set(dataset_by_id)
    if extra_ids:
        result.update(status='MISMATCH', extra_in_cache=sorted(extra_ids, key=str))
        return result

    # 비교
    for dq in dataset_questions:
        cq_id = dq["id"]
        cq = cache_by_id.get(cq_id)

        if not cq:
            result["missing_in_cache"].append(cq_id)
            continue

        # 비교 항목
        mismatches = []

        # 캐시에 question/query가 없으면 해당 필드를 '비교 불가'로 집계한다.
        # ID·데이터셋 해시 대조 결과와 실제 텍스트 비교 범위를 구분한다.
        cache_question = cq.get("question")
        if cache_question is None:
            result["unverified"]["question"] += 1
        elif dq.get("question") != cache_question:
            mismatches.append({
                "field": "question",
                "dataset": (dq.get("question") or "")[:60] + "...",
                "cache": cache_question[:60] + "..."
            })

        # 쿼리 비교 (dataset: cypher, cache: query)
        dataset_query = dq.get("cypher", "")
        cache_query = cq.get("query")
        if cache_query is None:
            result["unverified"]["query"] += 1
        elif dataset_query != cache_query:
            mismatches.append({
                "field": "query",
                "dataset": dataset_query[:60] + "...",
                "cache": cache_query[:60] + "..."
            })

        if mismatches:
            result["mismatched"].append({
                "id": cq_id,
                "issues": mismatches
            })
        else:
            result["matched"] += 1

    # 최종 상태 결정
    if not hash_valid or result["missing_in_cache"] or result["mismatched"]:
        result["status"] = "MISMATCH"
    else:
        result["status"] = "SYNCED"

    return result


def print_report(results: list[dict]) -> tuple[int, int]:
    """검증 결과 리포트 출력. (total, synced) 반환."""
    print("=" * 80)
    print("캐시 동기화 검증 결과")
    print("=" * 80)
    print()

    total_cqs = 0
    synced_cqs = 0

    for r in results:
        wg = r["wg"]
        phase = r["phase"]
        status = r["status"]

        status_icon = {
            "SYNCED": "✅",
            "MISMATCH": "⚠️",
            "NO_CACHE": "❓",
            "NO_DATASET": "❓",
            "LOAD_ERROR": "❌"
        }.get(status, "❓")

        print(f"{wg} Phase-{phase}: {status_icon} {status}")

        if status == "SYNCED":
            hash_icon = "🔒" if r.get("hash_status") == "MATCH" else "⚠️" if r.get("hash_status") == "NO_HASH" else "❓"
            hash_info = f" (hash: {r.get('hash_status', 'N/A')})" if r.get("hash_status") else ""
            print(f"  → {r['total_cqs']}개 CQ 모두 동기화됨 {hash_icon}{hash_info}")
            skipped = [f"{f} {n}건" for f, n in r["unverified"].items() if n]
            if skipped:
                print(f"     비교 불가 (캐시에 필드 없음): {', '.join(skipped)}")
            total_cqs += r['total_cqs']
            synced_cqs += r['total_cqs']

        elif status == "MISMATCH":
            total_cqs += r['total_cqs']
            synced_cqs += r['matched']

            if r["hash_status"] != "MATCH":
                print(f"  → 데이터셋 해시 검증: {r['hash_status']}")
            if r["missing_in_cache"]:
                print(f"  → 캐시 누락: {r['missing_in_cache']}")
            if r.get('extra_in_cache'):
                print(f"  → 데이터셋에 없는 캐시 ID: {r['extra_in_cache']}")

            if r["mismatched"]:
                print(f"  → 불일치 {len(r['mismatched'])}건:")
                for m in r["mismatched"]:
                    print(f"    [{m['id']}]")
                    for issue in m["issues"]:
                        print(f"      - {issue['field']}: dataset ≠ cache")

        elif status == "NO_CACHE":
            total_cqs += r['total_cqs']
            print("  → 캐시 파일 없음 (cq_cypher_results.json)")

        elif status == "NO_DATASET":
            print("  → 데이터셋 없음 (cq_test_dataset.json)")
        elif status == 'LOAD_ERROR':
            total_cqs += r['total_cqs']
            print(f"  → 입력 확인 실패: {r.get('error', 'JSON 입력을 확인하세요')}")

        print()

    # 요약
    print("=" * 80)
    print("요약")
    print("=" * 80)
    synced_phases = sum(1 for r in results if r["status"] == "SYNCED")
    total_phases = len(results)

    print(f"WG×Phase 동기화: {synced_phases}/{total_phases}")
    print(f"CQ 동기화: {synced_cqs}/{total_cqs} ({synced_cqs * 100 // max(total_cqs, 1)}%)")

    # 내용 불일치와 입력 파일 부재를 각각 집계하고 조치 문구를 출력한다.
    mismatch_n = sum(1 for r in results if r["status"] == "MISMATCH")
    no_data_n = sum(1 for r in results if r["status"] in ("NO_DATASET", "NO_CACHE"))
    unverified_n = sum(1 for r in results if any(r["unverified"].values()))

    if mismatch_n:
        print(f"\n⚠️ {mismatch_n}개 WG×Phase에서 캐시 불일치가 발견되었습니다.")
        print("   해당 Phase의 validation 스크립트를 실행하여 캐시를 재생성하세요.")
    elif synced_phases == total_phases:
        print("\n✅ 모든 WG×Phase 캐시가 데이터셋과 동기화되어 있습니다.")
    else:
        print(f"\n검증 미완료: {total_phases - synced_phases}개 WG×Phase의 입력·결과를 확인하세요.")

    if no_data_n:
        print(f"   ❓ dataset/cache 부재 {no_data_n}건 — 해당 WG가 그 Phase의 CQ를 갖지 않으면 정상.")
    if unverified_n:
        print(f"   ⚠️ {unverified_n}개 WG×Phase는 캐시에 question/query 필드가 없어 해당 필드를")
        print("      비교하지 못했습니다. 그 범위의 SYNCED 는 ID 일치까지만 뜻합니다.")

    return total_cqs, synced_cqs


def main():
    parser = argparse.ArgumentParser(description="CQ 캐시 동기화 검증")
    parser.add_argument("--phase", type=int, choices=PHASES, help="특정 Phase만 검증 (1-5)")
    parser.add_argument("--wg", help="특정 WG만 검증 (예: RAN1)")
    args = parser.parse_args()

    phases_to_check = [args.phase] if args.phase else PHASES

    wgs = discover_wgs()
    if args.wg:
        if args.wg not in wgs:
            print(f"🔴 WG '{args.wg}' 미발견. {roots_desc()} 실재 분기: {wgs or '없음'}")
            return 2
        wgs = [args.wg]

    targets = discover_targets(wgs, phases_to_check)
    if not targets:
        # 부재를 NO_DATASET 으로 보고하며 통과하지 않는다. 대상 0건은 데이터가
        # 동기화됐다는 뜻이 아니라 이 도구가 데이터를 못 찾았다는 뜻이다.
        print(f"🔴 검증 대상 0건 — [{roots_desc()}]/{{WG}}/phase-{{N}} 에서 "
              f"아무것도 발견하지 못했습니다.")
        print(f"   발견된 WG: {wgs or '없음'} / 요청 Phase: {phases_to_check}")
        return 2

    results = [validate_phase(wg, phase) for wg, phase in targets]

    total, synced = print_report(results)

    # Exit code: 0 if all synced, 1 otherwise
    return 0 if results and all(r["status"] == "SYNCED" for r in results) else 1


if __name__ == "__main__":
    exit(main())
