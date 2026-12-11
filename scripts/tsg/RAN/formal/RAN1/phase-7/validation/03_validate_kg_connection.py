#!/usr/bin/env python3
"""
Phase-7 검증: KG 연동 확인

Phase-7 최신판 청크의 출처 release로 구성한 Section ID를 Phase-3 입력에서 검증.
Neo4j 불필요 — Phase-3 로더가 KG 에 싣는 release-aware sections.jsonld 에서 직접 sectionId 를
추출하여 비교한다. 로더가 읽지 않는 release-aware 이전 스냅숏과 비교하면 KG 에 없는 ID 끼리
맞춰 보는 셈이라 조인이 끊겨도 PASS 가 나온다.

검증 로직:
  1. Phase-7 chunks.json의 명시 release → KG Section ID 구성
  2. Phase-3 sections.jsonld → @id에서 sectionId 추출
  3. 교집합/차집합 계산
  4. 불일치 원인 분류

사용법:
    python3 03_validate_kg_connection.py
"""

import json
import re
import sys
from pathlib import Path
from collections import defaultdict

# =============================================================================
# 설정
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common import axis
from common.atomic_io import write_json_atomic  # noqa: E402
CHUNKS_BASE = PROJECT_ROOT / "vectordb" / "parsed" / "ts" / "RAN1"
SECTIONS_JSONLD = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-3" / "RAN1" / "release-aware" / "sections.jsonld"
PARSED_TS_BASE = None
OUTPUT_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-7" / "kg_connection_results.json"


# =============================================================================
# 데이터 로드
# =============================================================================

def _text(value, label):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{label}는 빈 값이 아닌 문자열이어야 합니다")
    return value


def _release(value):
    value = _text(value, "release")
    if not re.fullmatch(r"Rel-\d+", value):
        raise ValueError("release 형식은 Rel-N이어야 합니다")
    return value


def _section_parts(section_id):
    section_id = _text(section_id, "sectionId")
    match = re.fullmatch(r"(.+)-(Rel-\d+)-(.+)", section_id)
    if not match:
        raise ValueError("release가 명시된 Section ID가 필요합니다")
    spec, release, ident = match.groups()
    _text(spec, "specNumber")
    _section_ident(ident)
    return spec, release, ident


def _section_ident(ident, section_number=None):
    ident = _text(ident, "절 식별 부분")
    if any(ch.isspace() for ch in ident) or '/' in ident or ident.startswith('Rel-'):
        raise ValueError("절 식별 부분의 형식이 잘못됐습니다")
    if section_number is not None:
        number = _text(section_number, "sectionNumber")
        suffix = ident[len(number):] if ident.startswith(number) else None
        if suffix != '' and not (suffix and re.fullmatch(r"-dup\d+", suffix)):
            raise ValueError("sectionNumber와 Section ID가 서로 다릅니다")
    return ident


def _kg_section_id(chunk, metadata):
    section_id = _text(chunk.get("sectionId"), "sectionId")
    if re.fullmatch(r".+-Rel-\d+-.+", section_id):
        spec, release, ident = _section_parts(section_id)
    else:
        # 최신판 producer가 기록한 판을 쓰며, 다른 release를 추측하지 않는다.
        spec = _text(metadata.get("specNumber"), "specNumber")
        release = _release(metadata.get("release"))
        prefix = spec + '-'
        if not section_id.startswith(prefix):
            raise ValueError("specNumber와 Section ID가 서로 다릅니다")
        ident = _section_ident(section_id[len(prefix):])
        section_id = f"{spec}-{release}-{ident}"

    for record in (metadata, chunk):
        if "specNumber" in record and _text(record["specNumber"], "specNumber") != spec:
            raise ValueError("specNumber와 Section ID가 서로 다릅니다")
        if "release" in record and _release(record["release"]) != release:
            raise ValueError("release와 Section ID가 서로 다릅니다")
    if "sectionNumber" in chunk:
        _section_ident(ident, _text(chunk["sectionNumber"], "sectionNumber"))
    # 보강 payload를 판의 출처 대신 쓰지 않으며, 명시한 판과의 모순은 허용하지 않는다.
    if "specReleases" in chunk:
        releases = chunk["specReleases"]
        if not isinstance(releases, list) or not releases:
            raise ValueError("specReleases는 빈 값이 아닌 release 목록이어야 합니다")
        if release not in [_release(value) for value in releases]:
            raise ValueError("specReleases에 명시한 release가 없습니다")
    return section_id


def load_phase7_section_ids() -> dict[str, list[str]]:
    """최신판 청크의 출처 판으로 KG Section ID를 구성한다. 원 ID는 쓰지 않는다."""
    section_chunks = defaultdict(list)
    chunk_ids = set()

    for spec_dir in sorted(CHUNKS_BASE.iterdir()):
        if not spec_dir.is_dir():
            continue
        chunks_file = spec_dir / "chunks.json"
        if not chunks_file.exists():
            continue
        with open(chunks_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if isinstance(data, list):
            metadata, chunks = {}, data
        elif isinstance(data, dict):
            metadata, chunks = data, data.get("chunks")
            if "release" in metadata:
                _release(metadata["release"])
            if "specNumber" in metadata:
                _text(metadata["specNumber"], "specNumber")
        else:
            raise ValueError("청크 입력은 객체 또는 배열이어야 합니다")
        if not isinstance(chunks, list):
            raise ValueError("chunks는 배열이어야 합니다")
        for chunk in chunks:
            if not isinstance(chunk, dict):
                raise ValueError("청크는 객체여야 합니다")
            chunk_id = _text(chunk.get("chunkId"), "chunkId")
            if chunk_id in chunk_ids:
                raise ValueError("chunkId가 중복됐습니다")
            chunk_ids.add(chunk_id)
            section_chunks[_kg_section_id(chunk, metadata)].append(chunk_id)

    return dict(section_chunks)


def load_phase3_section_ids() -> set[str]:
    """실제 로더 입력의 release-aware Section ID를 추출한다."""
    if PARSED_TS_BASE is not None:
        section_ids = set()
        paths = sorted(PARSED_TS_BASE.glob("ts_*_Rel-*.json"))
        if not paths:
            raise ValueError("Phase-3 parsed TS inputs are missing")
        for path in paths:
            data = json.loads(path.read_text(encoding="utf-8"))
            for section in data["sections"]:
                sec_id = _text(section.get("sectionId"), "sectionId")
                spec, release, ident = _section_parts(sec_id)
                if spec != data["spec_number"] or release != data["release"]:
                    raise ValueError("Phase-3 Section ID and document edition differ")
                _section_ident(ident, section["sectionNumber"])
                if sec_id in section_ids:
                    raise ValueError("Phase-3 Section ID is duplicated")
                section_ids.add(sec_id)
        return section_ids
    with open(SECTIONS_JSONLD, 'r', encoding='utf-8') as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("@graph", []), list):
        raise ValueError("Phase-3 입력은 @graph 배열을 가진 객체여야 합니다")

    section_ids = set()
    prefix = "tdoc:section/"
    for item in data.get("@graph", []):
        if not isinstance(item, dict):
            raise ValueError("Phase-3 항목은 객체여야 합니다")
        item_id = item.get("@id", "")
        if not isinstance(item_id, str):
            raise ValueError("Phase-3 @id는 문자열이어야 합니다")
        if item_id.startswith(prefix):
            sec_id = item_id[len(prefix):]
            _spec, _rel, ident = _section_parts(sec_id)
            if sec_id in section_ids:
                raise ValueError("Phase-3 Section ID가 중복됐습니다")
            if "sectionId" in item and item["sectionId"] != sec_id:
                raise ValueError("Phase-3 @id와 sectionId가 서로 다릅니다")
            if "sectionNumber" in item:
                _section_ident(ident, _text(item["sectionNumber"], "sectionNumber"))
            section_ids.add(sec_id)
    return section_ids


# =============================================================================
# 분류 로직
# =============================================================================

def classify_mismatch(sec_id: str, in_phase7: bool, in_phase3: bool) -> str:
    """불일치 원인 분류."""
    try:
        _spec, _release, sec_num = _section_parts(sec_id)
    except ValueError:
        return "invalid_format"

    if in_phase7 and not in_phase3:
        # Phase-7에만 있음
        if sec_num == "9.A" or sec_num.endswith(".A"):
            return "hybrid_section_not_in_phase3"
        return "phase7_only"

    if not in_phase7 and in_phase3:
        # Phase-3에만 있음
        # References (section 2)
        if sec_num == "2":
            return "references_excluded"
        # Change History는 보통 마지막 섹션
        return "container_or_excluded"

    return "unknown"


# =============================================================================
# 메인
# =============================================================================

def main():
    import argparse
    global CHUNKS_BASE, SECTIONS_JSONLD, PARSED_TS_BASE, OUTPUT_PATH
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wg", choices=[f"RAN{i}" for i in range(1, 6)], default=None)
    args = parser.parse_args()
    if args.wg is not None:
        CHUNKS_BASE = PROJECT_ROOT / "vectordb/parsed/ts" / args.wg
        SECTIONS_JSONLD = axis.tree_path("ontology_instances", wg=args.wg, phase=3) / "release-aware/sections.jsonld"
        PARSED_TS_BASE = (PROJECT_ROOT / "ontology/output/tsg/RAN/formal/parsed_ts" / args.wg
                          if args.wg in {"RAN4", "RAN5"} else None)
        OUTPUT_PATH = axis.tree_path("logs", wg=args.wg, phase=7) / "kg_connection_results.json"
    print("=" * 60)
    print("Phase-7 검증: KG 연동 확인 (Phase-3 실제 적재 입력 비교)")
    print("=" * 60)

    # 1. Phase-7 sectionId 로드
    print("\n[1] Phase-7 sectionId 로드")
    try:
        phase7_map = load_phase7_section_ids()
    except (OSError, ValueError) as error:
        print(f"  [ERROR] Phase-7 입력을 확인할 수 없습니다: {error}")
        return "FAIL"
    if not phase7_map:
        print("  [ERROR] 검사할 Phase-7 절이 없습니다.")
        return "FAIL"
    phase7_ids = set(phase7_map.keys())
    total_chunks = sum(len(v) for v in phase7_map.values())
    print(f"  Unique sectionId: {len(phase7_ids)}")
    print(f"  Total chunks: {total_chunks}")

    # 2. Phase-3 sectionId 로드
    print("\n[2] Phase-3 sectionId 로드")
    if PARSED_TS_BASE is None and not SECTIONS_JSONLD.exists():
        print(f"  [ERROR] {SECTIONS_JSONLD} 파일이 없습니다.")
        return "FAIL"

    try:
        phase3_ids = load_phase3_section_ids()
    except (OSError, ValueError) as error:
        print(f"  [ERROR] Phase-3 입력을 확인할 수 없습니다: {error}")
        return "FAIL"
    if not phase3_ids:
        print("  [ERROR] Phase-3 실제 적재 입력에 절이 없습니다.")
        return "FAIL"
    print(f"  Total sections: {len(phase3_ids)}")

    # 3. 집합 연산
    print("\n[3] 교집합/차집합 계산")
    matched = phase7_ids & phase3_ids
    phase7_only = phase7_ids - phase3_ids
    phase3_only = phase3_ids - phase7_ids

    match_rate = len(matched) / len(phase7_ids) * 100 if phase7_ids else 0

    print(f"  교집합 (매칭): {len(matched)}")
    print(f"  Phase-7에만: {len(phase7_only)}")
    print(f"  Phase-3에만: {len(phase3_only)}")
    print(f"  매칭률: {match_rate:.1f}%")

    # 4. 불일치 분석
    print("\n[4] 불일치 분석")

    # Phase-7 only
    phase7_only_classified = []
    if phase7_only:
        print(f"\n  Phase-7에만 있는 sectionId ({len(phase7_only)}건):")
        for sec_id in sorted(phase7_only):
            reason = classify_mismatch(sec_id, True, False)
            chunk_count = len(phase7_map.get(sec_id, []))
            print(f"    {sec_id} ({chunk_count} chunks) — {reason}")
            phase7_only_classified.append({
                "sectionId": sec_id,
                "chunkCount": chunk_count,
                "reason": reason,
                "chunkIds": phase7_map.get(sec_id, []),
            })
    else:
        print("  Phase-7에만 있는 sectionId: 없음")

    # Phase-3 only (요약만)
    phase3_only_classified = []
    if phase3_only:
        print(f"\n  Phase-3에만 있는 sectionId ({len(phase3_only)}건):")
        # Spec별 그룹화
        spec_groups = defaultdict(list)
        for sec_id in sorted(phase3_only):
            spec = sec_id.split("-")[0] if "-" in sec_id else "unknown"
            spec_groups[spec].append(sec_id)

        for spec, ids in sorted(spec_groups.items()):
            print(f"    {spec}: {len(ids)}건 — {', '.join(ids[:5])}"
                  + (f" ... (+{len(ids)-5})" if len(ids) > 5 else ""))
            for sec_id in ids:
                reason = classify_mismatch(sec_id, False, True)
                phase3_only_classified.append({
                    "sectionId": sec_id,
                    "reason": reason,
                })
    else:
        print("  Phase-3에만 있는 sectionId: 없음")

    # 5. Spec별 매칭 통계
    print("\n[5] Spec별 매칭 통계")
    spec_stats = defaultdict(lambda: {"phase7": 0, "matched": 0, "phase7_only": 0})
    for sec_id in phase7_ids:
        spec = sec_id.split("-")[0]
        spec_stats[spec]["phase7"] += 1
        if sec_id in matched:
            spec_stats[spec]["matched"] += 1
        else:
            spec_stats[spec]["phase7_only"] += 1

    print(f"  {'Spec':<10} {'Phase-7':>8} {'Matched':>8} {'P7 Only':>8} {'Rate':>8}")
    print(f"  {'-'*10} {'-'*8} {'-'*8} {'-'*8} {'-'*8}")
    for spec in sorted(spec_stats.keys()):
        s = spec_stats[spec]
        rate = s["matched"] / s["phase7"] * 100 if s["phase7"] else 0
        print(f"  {spec:<10} {s['phase7']:>8} {s['matched']:>8} {s['phase7_only']:>8} {rate:>7.1f}%")

    total_phase7 = sum(s["phase7"] for s in spec_stats.values())
    total_matched = sum(s["matched"] for s in spec_stats.values())
    total_p7only = sum(s["phase7_only"] for s in spec_stats.values())
    print(f"  {'TOTAL':<10} {total_phase7:>8} {total_matched:>8} {total_p7only:>8} {match_rate:>7.1f}%")

    # 6. 결과 판정
    print(f"\n{'=' * 60}")
    if match_rate >= 99.0:
        overall = "PASS"
    elif match_rate >= 95.0:
        overall = "WARN"
    else:
        overall = "FAIL"

    print(f"  KG 연동 결과: {overall} (매칭률 {match_rate:.1f}%)")
    if phase7_only:
        print(f"  예상 불일치: {len(phase7_only)}건")
        for item in phase7_only_classified:
            print(f"    - {item['sectionId']}: {item['reason']}")
    print(f"{'=' * 60}")

    # 7. JSON 출력
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    output = {
        "overall": overall,
        "matchRate": round(match_rate, 2),
        "phase7Sections": len(phase7_ids),
        "phase3Sections": len(phase3_ids),
        "matched": len(matched),
        "phase7Only": len(phase7_only),
        "phase3Only": len(phase3_only),
        "phase7OnlyDetails": phase7_only_classified,
        "phase3OnlyDetails": phase3_only_classified,
        "specStats": {
            spec: dict(stats) for spec, stats in sorted(spec_stats.items())
        },
    }
    write_json_atomic(OUTPUT_PATH, output)
    print(f"\n  결과 저장: {OUTPUT_PATH}")
    return overall


if __name__ == "__main__":
    # PASS 가 아니면(입력 파일이 없는 경우 포함) 게이트는 닫히지 않는다.
    sys.exit(0 if main() == "PASS" else 1)
