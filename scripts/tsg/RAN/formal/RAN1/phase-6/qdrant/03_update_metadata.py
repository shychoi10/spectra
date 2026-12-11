#!/usr/bin/env python3
"""
Phase-6 Qdrant 메타데이터 업데이트
- 벡터는 유지하고 메타데이터(source, release, agendaItem, title, type)만 업데이트
- chunks.json의 enriched 메타데이터를 Qdrant에 반영

사용법:
    python 03_update_metadata.py [--wg RAN1] [--dry-run]
"""

import json
import sys
import argparse
import importlib.util
from pathlib import Path
from datetime import datetime
from collections import defaultdict
import time

from qdrant_client import QdrantClient


# =============================================================================
# 설정
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[7]
LOG_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal"
DEFAULT_WG = "RAN1"

QDRANT_HOST = "localhost"
QDRANT_PORT = 6333

# RAN1 전용 (CLAUDE.md RAN별 독립 구현 원칙)
# 다른 WG는 scripts/tsg/RAN/formal/RAN{2~5}/phase-6/qdrant/03_update_metadata.py 각자 운영
WG_COLLECTION = {
    "RAN1": "ran1_tdoc_chunks",
}

BATCH_SIZE = 1000


def get_parsed_base(wg: str) -> Path:
    return PROJECT_ROOT / "vectordb" / "parsed" / "tdocs" / wg


# =============================================================================
# 유틸리티
# =============================================================================

# 청크 열거, 다른 회의에 잘못 복사된 문서 제외, payload 값, point ID는 적재기의 함수를 재사용한다.
# 메타데이터 갱신과 본문 적재에 같은 type 및 문서 선택 규칙을 적용하기 위해서다.
_spec = importlib.util.spec_from_file_location("p6_loader", Path(__file__).with_name("02_load_qdrant.py"))
LOADER = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LOADER)
from common.atomic_io import write_json_atomic
META_FIELDS = ("source", "release", "agendaItem", "title", "type")


def load_metadata_from_chunks(base_path: Path) -> dict[int, dict]:
    """
    chunks.json에서 메타데이터 로드

    Returns:
        {point_id: {source, release, agendaItem, title, type}}
    """
    metadata_map = {}
    for chunk in LOADER.load_chunks_from_directory(base_path):
        kept, _ = LOADER.drop_misplaced([chunk])
        for c in kept:
            metadata_map[LOADER.generate_point_id(c["tdocNumber"], c["chunkIndex"])] = {f: c[f] for f in META_FIELDS}
    return metadata_map


# =============================================================================
# 메인
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Phase-6 Qdrant 메타데이터 업데이트")
    parser.add_argument("--dry-run", action="store_true", help="실제 업데이트 없이 통계만 출력")
    parser.add_argument("--wg", type=str, default=DEFAULT_WG, help=f"Working Group (기본: {DEFAULT_WG})")
    args = parser.parse_args()

    PARSED_BASE = get_parsed_base(args.wg)
    COLLECTION_NAME = WG_COLLECTION.get(args.wg, f"{args.wg.lower()}_tdoc_chunks")

    print("=" * 70)
    print(f"Phase-6 Qdrant 메타데이터 업데이트 [WG: {args.wg}]")
    print("=" * 70)
    print(f"입력: {PARSED_BASE}")
    print(f"컬렉션: {COLLECTION_NAME}")
    print(f"Dry run: {args.dry_run}")
    print("=" * 70)

    start_time = time.time()

    client = None
    try:
        # 1. Qdrant 연결
        print("\n[1] Qdrant 연결")
        try:
            client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)
            info = client.get_collection(COLLECTION_NAME)
            print(f"  ✅ 연결 성공 - 포인트 수: {info.points_count:,}")
        except Exception as e:
            print(f"  ❌ 연결 실패: {e}")
            return 1

        # 2. chunks.json에서 메타데이터 로드
        print("\n[2] chunks.json 메타데이터 로드")
        metadata_map = load_metadata_from_chunks(PARSED_BASE)
        print(f"  로드된 청크: {len(metadata_map):,}개")
        if not metadata_map:
            print("  갱신 대상 청크가 없습니다.")
            return 1

        # 통계
        with_source = sum(1 for m in metadata_map.values() if m["source"])
        with_release = sum(1 for m in metadata_map.values() if m["release"])
        with_agenda = sum(1 for m in metadata_map.values() if m["agendaItem"])
        with_type = sum(1 for m in metadata_map.values() if m["type"])

        print(f"  - source 있음: {with_source:,} ({with_source/len(metadata_map)*100:.1f}%)")
        print(f"  - release 있음: {with_release:,} ({with_release/len(metadata_map)*100:.1f}%)")
        print(f"  - agendaItem 있음: {with_agenda:,} ({with_agenda/len(metadata_map)*100:.1f}%)")
        print(f"  - type 있음: {with_type:,} ({with_type/len(metadata_map)*100:.1f}%)")

        if args.dry_run:
            print("\n⚠️ Dry run 모드 - 실제 업데이트 없이 종료")
            return 0

        # 3. 배치 업데이트 (동일 메타데이터를 가진 포인트들을 그룹화)
        print("\n[3] Qdrant 메타데이터 업데이트")

        # 메타데이터별로 포인트 그룹화 (동일한 Tdoc의 청크들은 같은 메타데이터)
        meta_to_points = defaultdict(list)
        for point_id, meta in metadata_map.items():
            meta_key = (tuple(meta["source"]), meta["release"], meta["agendaItem"], meta["title"], meta["type"])
            meta_to_points[meta_key].append(point_id)

        print(f"  고유 메타데이터 그룹: {len(meta_to_points):,}개")

        total_updated = 0
        failed_batches = 0
        total_groups = len(meta_to_points)

        for idx, (meta_key, point_ids_group) in enumerate(meta_to_points.items()):
            source, release, agendaItem, title, doc_type = meta_key

            # 배치로 포인트 업데이트
            for i in range(0, len(point_ids_group), BATCH_SIZE):
                batch_ids = point_ids_group[i:i + BATCH_SIZE]

                try:
                    client.set_payload(
                        collection_name=COLLECTION_NAME,
                        payload={
                            "source": list(source),
                            "release": release,
                            "agendaItem": agendaItem,
                            "title": title,
                            "type": doc_type
                        },
                        points=batch_ids
                    )
                    total_updated += len(batch_ids)
                except Exception as e:
                    failed_batches += 1
                    print(f"  ⚠️ 배치 에러: {e}")

            if (idx + 1) % 1000 == 0 or idx == total_groups - 1:
                print(f"  진행: {idx + 1:,}/{total_groups:,} 그룹 "
                      f"({total_updated:,} 포인트 업데이트됨)")

        elapsed = time.time() - start_time

        # 4. 결과 출력
        print("\n" + "=" * 70)
        print("업데이트 완료")
        print("=" * 70)
        print(f"  총 청크: {len(metadata_map):,}개")
        print(f"  메타데이터 그룹: {total_groups:,}개")
        print(f"  업데이트됨: {total_updated:,}개")
        print(f"  소요 시간: {elapsed:.1f}초")
        print(f"  처리 속도: {total_updated/elapsed:.0f} 포인트/초")

        # 결과 저장
        log_dir = LOG_DIR / args.wg / "phase-6"
        log_dir.mkdir(parents=True, exist_ok=True)
        report_file = log_dir / f"qdrant_metadata_update_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

        write_json_atomic(report_file, {
            "timestamp": datetime.now().isoformat(),
            "total_chunks": len(metadata_map),
            "metadata_groups": total_groups,
            "updated": total_updated,
            "failed_batches": failed_batches,
            "status": "FAIL" if failed_batches else "PASS",
            "elapsed_seconds": round(elapsed, 1),
            "coverage": {
                "with_source": with_source,
                "with_release": with_release,
                "with_agendaItem": with_agenda,
                "with_type": with_type
            }
        })

        print(f"\n📁 리포트 저장: {report_file}")
        return 1 if failed_batches else 0
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    sys.exit(main())
