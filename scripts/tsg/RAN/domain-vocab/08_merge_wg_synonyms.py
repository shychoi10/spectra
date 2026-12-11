#!/usr/bin/env python3
"""
전 WG 도메인 사전 통합 → domain_synonyms_merged.json

ontology/config/tsg/RAN/formal/RAN{N}/domain_synonyms.json 스캔,
도메인 키 충돌 시 ts_terms/korean 합집합, wg_sources로 출처 추적.
WG 사전 파일을 하나도 찾지 못하면 기존 통합 사전을 보존하고 exit 1로 중단한다.

Usage:
  python 08_merge_wg_synonyms.py
  python 08_merge_wg_synonyms.py --wgs RAN1 RAN2
  python 08_merge_wg_synonyms.py --scope-file logs/common/bootstrap/scope.json
"""

import argparse
from copy import deepcopy
import json
import sys
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = next(_p for _p in Path(__file__).resolve().parents if (_p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from curated_vocabulary import write_json  # noqa: E402
CONFIG_DIR = PROJECT_ROOT / "ontology/config"
WG_CONFIG_ROOT = axis.tree_path("ontology_config", tsg="RAN")
OUTPUT_FILE = CONFIG_DIR / "domain_synonyms_merged.json"


def _discover_wg_files(selected: list[str] | None = None) -> list[tuple[str, Path]]:
    """WG별 동의어 파일 자동 탐색. (wg_name, path) 목록 반환."""
    result = []
    if selected is not None:
        for wg in selected:
            if wg not in {f"RAN{i}" for i in range(1, 6)}:
                raise ValueError(f"지원하지 않는 WG: {wg}")
            path = WG_CONFIG_ROOT / wg / "domain_synonyms.json"
            if not path.exists():
                raise FileNotFoundError(f"선택한 WG 사전 없음: {path}")
            result.append((wg, path))
        return result
    if not WG_CONFIG_ROOT.is_dir():
        return result
    for wg_dir in sorted(WG_CONFIG_ROOT.iterdir()):
        if not wg_dir.is_dir() or not wg_dir.name.startswith("RAN"):
            continue
        synonyms_file = wg_dir / "domain_synonyms.json"
        if synonyms_file.exists():
            result.append((wg_dir.name, synonyms_file))
    return result


def _merge_lists(a: list, b: list) -> list:
    """중복 제거 합집합 (순서 보존)"""
    seen = set()
    out = []
    a = [a] if isinstance(a, str) else a
    b = [b] if isinstance(b, str) else b
    for item in a + b:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _merge_value(left, right):
    """수동 별칭 사전과 IE/WID 목록의 중첩 구조를 보존한다."""
    if isinstance(left, dict) and isinstance(right, dict):
        result = deepcopy(left)
        for key, value in right.items():
            result[key] = _merge_value(result[key], value) if key in result else deepcopy(value)
        return result
    if isinstance(left, list) and isinstance(right, list):
        return _merge_lists(left, right)
    return deepcopy(left)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--wgs", nargs="+", help="통합할 WG. 명시한 사전이 모두 있어야 한다")
    selection.add_argument("--scope-file", type=Path, help="bootstrap scope.json의 선택 WG만 통합한다")
    args = parser.parse_args(argv)
    selected = args.wgs
    if args.scope_file:
        with args.scope_file.open(encoding="utf-8") as stream:
            scope = json.load(stream)
        selected = [wg for wg in scope["wgs"] if wg in {f"RAN{i}" for i in range(1, 6)}]
    if selected is not None:
        selected = list(dict.fromkeys(wg.upper() for wg in selected))
    print("=" * 60)
    print("전 WG 도메인 사전 통합")
    print("=" * 60)

    wg_files = _discover_wg_files(selected)
    print(f"\n[1] 발견된 WG 파일: {len(wg_files)}개")
    if not wg_files:
        print("❌ WG 도메인 사전 파일 없음 — 통합 사전을 저장하지 않습니다")
        raise SystemExit(1)
    for wg, p in wg_files:
        print(f"    - {wg}: {p.name}")

    merged = {}
    scalar_variants = {}
    stats = {"wg_count": len(wg_files), "conflicts": 0, "total_domains": 0}

    for wg, path in wg_files:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        synonyms = data.get("synonyms", {})

        for domain, info in synonyms.items():
            for field, value in info.items():
                if isinstance(value, (str, int, float, bool)) and field != "description":
                    scalar_variants.setdefault(domain, {}).setdefault(field, {})[wg] = value
            if domain not in merged:
                merged[domain] = {
                    **deepcopy(info),
                    "description": info.get("description", ""),
                    "ts_terms": list(info.get("ts_terms", [])),
                    "korean": _merge_lists([], info.get("korean", [])),
                    "related_sections": list(info.get("related_sections", [])),
                    "wg_sources": [wg]
                }
            else:
                # 충돌 → 합집합
                stats["conflicts"] += 1
                existing = merged[domain]
                existing["ts_terms"] = _merge_lists(existing["ts_terms"], info.get("ts_terms", []))
                existing["korean"] = _merge_lists(existing["korean"], info.get("korean", []))
                existing["related_sections"] = _merge_lists(existing["related_sections"], info.get("related_sections", []))
                if wg not in existing["wg_sources"]:
                    existing["wg_sources"].append(wg)
                # description: 더 긴 것 채택
                new_desc = info.get("description", "")
                if len(new_desc) > len(existing["description"]):
                    existing["description"] = new_desc
                for field, value in info.items():
                    if field in {"description", "ts_terms", "korean", "related_sections", "wg_sources"}:
                        continue
                    if field not in existing:
                        existing[field] = deepcopy(value)
                    else:
                        existing[field] = _merge_value(existing[field], value)

    # Scalar context/source differences remain attributable to each WG without changing
    # the existing flattened fields consumed by retrieval.
    for domain in merged:
        variants = {field: values for field, values in scalar_variants.get(domain, {}).items()
                    if len(set(values.values())) > 1}
        if variants:
            merged[domain]["wg_field_variants"] = variants

    stats["total_domains"] = len(merged)

    # 통계
    print("\n[2] 통합 결과:")
    print(f"    - 전체 도메인: {stats['total_domains']}개")
    print(f"    - 키 충돌 (합집합 처리): {stats['conflicts']}건")

    multi_wg = {k: v for k, v in merged.items() if len(v["wg_sources"]) > 1}
    if multi_wg:
        print(f"\n[3] 다중 WG 도메인 ({len(multi_wg)}개):")
        for domain, info in multi_wg.items():
            print(f"    - {domain}: {', '.join(info['wg_sources'])}")

    # 저장
    output_data = {
        "metadata": {
            "version": "1.0.0",
            "created": datetime.now().strftime("%Y-%m-%d"),
            "description": "전 WG 통합 도메인 사전",
            "source_wgs": [wg for wg, _ in wg_files],
            "conflicts_resolved": stats["conflicts"]
        },
        "synonyms": merged,
        "statistics": stats
    }

    write_json(OUTPUT_FILE, output_data)

    print(f"\n[4] 저장: {OUTPUT_FILE}")
    print(f"\n✅ 완료! ({stats['total_domains']}개 도메인, {len(wg_files)}개 WG)")


if __name__ == "__main__":
    main()
