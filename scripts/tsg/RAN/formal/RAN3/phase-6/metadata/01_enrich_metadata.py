#!/usr/bin/env python3
"""
Phase-6 Neo4j 메타데이터 연동
Phase 1-5 KG에서 Tdoc 메타데이터를 가져와 chunks.json에 추가

사용법:
    python 01_enrich_metadata.py [--wg RAN3] [--dry-run]
"""

import json
import os
import argparse
from pathlib import Path
import time

from neo4j import GraphDatabase


# =============================================================================
# 설정
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[7]

import sys
# 공통 credentials 모듈이 저장소 루트의 `.env`에서 자격증명을 읽는다.
# 이 도구에는 별도의 기본 비밀번호를 두지 않는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, service_endpoints as endpoints  # noqa: E402
from common.tdoc_number import parent_tdoc_number  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
DEFAULT_WG = "RAN3"

# WG별 TDoc 접두사 (Neo4j 쿼리용)
WG_TDOC_PREFIX = {
    "RAN3": "R3-",
}

def get_parsed_base(wg: str) -> Path:
    return PROJECT_ROOT / "vectordb" / "parsed" / "tdocs" / wg

NEO4J_URI = endpoints.neo4j_uri("RAN3")
NEO4J_AUTH = credentials.neo4j_auth()


# =============================================================================
# Neo4j 메타데이터 조회
# =============================================================================

def fetch_all_metadata(driver, tdoc_prefix: str = "R3-") -> dict[str, dict]:
    """
    Neo4j에서 전체 Tdoc 메타데이터 배치 조회

    Returns:
        {tdocNumber: {source, release, agendaItem, title, type}}
    """
    query = """
    MATCH (t:Tdoc)
    WHERE t.tdocNumber STARTS WITH $prefix
    OPTIONAL MATCH (t)-[:SUBMITTED_BY]->(c:Company)
    OPTIONAL MATCH (t)-[:TARGET_RELEASE]->(r:Release)
    OPTIONAL MATCH (t)-[:BELONGS_TO]->(a:AgendaItem)
    RETURN t.tdocNumber as tdocNumber,
           t.title as title,
           t.type as type,
           collect(DISTINCT c.companyName) as sources,
           r.releaseName as release,
           a.agendaNumber as agendaItem
    """

    metadata = {}

    with driver.session() as session:
        result = session.run(query, prefix=tdoc_prefix)

        for record in result:
            tdoc_number = record["tdocNumber"]
            if tdoc_number:
                metadata[tdoc_number] = {
                    "title": record["title"] or "",
                    "type": record["type"] or "",
                    "source": [s for s in (record["sources"] or []) if s],
                    "release": record["release"] or "",
                    "agendaItem": record["agendaItem"] or ""
                }

    return metadata


# =============================================================================
# chunks.json 업데이트
# =============================================================================

def update_chunks_files(parsed_base: Path, metadata: dict[str, dict], dry_run: bool = False) -> dict:
    """
    모든 chunks.json 파일의 metadata 필드 업데이트

    Returns:
        통계 정보
    """
    stats = {
        "total": 0,
        "updated": 0,
        "not_found": 0,
        "already_complete": 0,
        "errors": []
    }

    # 모든 meeting 디렉토리 순회
    for meeting_dir in sorted(parsed_base.iterdir()):
        if not meeting_dir.is_dir():
            continue

        meeting_id = meeting_dir.name

        # 모든 tdoc 디렉토리 순회
        for tdoc_dir in sorted(meeting_dir.iterdir()):
            if not tdoc_dir.is_dir():
                continue

            chunks_file = tdoc_dir / "chunks.json"
            if not chunks_file.exists():
                continue

            stats["total"] += 1
            tdoc_number = tdoc_dir.name

            try:
                # chunks.json 로드
                with open(chunks_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                # 현재 metadata
                current_meta = data.get("metadata", {})

                # Neo4j에서 메타데이터 찾기
                # 접미사가 붙은 첨부 번호의 KG 행에 제목·제출사가 모두 없으면 부모 TDoc의 행을 쓴다.
                # 파서의 resolve_metadata와 같은 규칙으로, 최소 backfill 노드의 type이 부모 유형을 덮지 않게 한다.
                neo4j_meta = metadata.get(tdoc_number)
                parent = parent_tdoc_number(tdoc_number)
                if parent in metadata and not (neo4j_meta and (neo4j_meta["title"] or neo4j_meta["source"])):
                    neo4j_meta = metadata[parent]
                if neo4j_meta is not None:

                    # 업데이트가 필요한지 확인
                    needs_update = (
                        not current_meta.get("source") or
                        not current_meta.get("release") or
                        not current_meta.get("agendaItem") or
                        not current_meta.get("title") or
                        not current_meta.get("type")
                    )

                    if needs_update:
                        # metadata 업데이트
                        updated_meta = {
                            "tdocNumber": tdoc_number,
                            "meetingId": meeting_id,
                            "source": neo4j_meta["source"] or current_meta.get("source", []),
                            "type": neo4j_meta["type"] or current_meta.get("type", ""),
                            "release": neo4j_meta["release"] or current_meta.get("release", ""),
                            "agendaItem": neo4j_meta["agendaItem"] or current_meta.get("agendaItem", ""),
                            "title": neo4j_meta["title"] or current_meta.get("title", "")
                        }

                        sys.path.insert(0, str(PROJECT_ROOT / 'scripts/tsg/RAN/formal/common'))
                        from tdoc_body_source_metadata import project as project_body_source_metadata
                        updated_meta = project_body_source_metadata(PROJECT_ROOT, Path(__file__).parents[2].name,
                            'tdoc', tdoc_number, {**current_meta, **updated_meta})
                        data["metadata"] = updated_meta

                        if not dry_run:
                            write_json_atomic(chunks_file, data)

                        stats["updated"] += 1
                    else:
                        stats["already_complete"] += 1
                else:
                    stats["not_found"] += 1

            except Exception as e:
                stats["errors"].append({
                    "tdocNumber": tdoc_number,
                    "error": str(e)
                })

    return stats


# =============================================================================
# 메인
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Phase-6 Neo4j 메타데이터 연동")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="실제 파일 수정 없이 통계만 출력"
    )
    parser.add_argument("--wg", type=str, choices=[DEFAULT_WG], default=DEFAULT_WG, help=f"Working Group (기본: {DEFAULT_WG})")

    args = parser.parse_args()

    PARSED_BASE = get_parsed_base(args.wg)
    tdoc_prefix = WG_TDOC_PREFIX[args.wg]

    print("=" * 70)
    print(f"Phase-6 Neo4j 메타데이터 연동 (WG: {args.wg})")
    print("=" * 70)
    print(f"입력: {PARSED_BASE}")
    print(f"Dry run: {args.dry_run}")
    print("=" * 70)

    # 1. Neo4j 연결 및 메타데이터 조회
    print("\n[1] Neo4j 메타데이터 조회")

    driver = None
    try:
        driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)

        start_time = time.time()
        metadata = fetch_all_metadata(driver, tdoc_prefix=tdoc_prefix)
        elapsed = time.time() - start_time

        print(f"  ✅ {len(metadata)}개 Tdoc 메타데이터 조회 ({elapsed:.1f}초)")

        # 통계
        with_source = sum(1 for m in metadata.values() if m["source"])
        with_release = sum(1 for m in metadata.values() if m["release"])
        with_agenda = sum(1 for m in metadata.values() if m["agendaItem"])

        print(f"  - source 있음: {with_source}")
        print(f"  - release 있음: {with_release}")
        print(f"  - agendaItem 있음: {with_agenda}")

    except Exception as e:
        print(f"  ❌ Neo4j 연결 실패: {e}")
        return 1
    finally:
        if driver is not None:
            driver.close()

    # 2. chunks.json 업데이트
    print("\n[2] chunks.json 업데이트")

    start_time = time.time()
    stats = update_chunks_files(PARSED_BASE, metadata, dry_run=args.dry_run)
    elapsed = time.time() - start_time

    print(f"  총 파일: {stats['total']}")
    print(f"  업데이트됨: {stats['updated']}")
    print(f"  이미 완전함: {stats['already_complete']}")
    print(f"  Neo4j에 없음: {stats['not_found']}")
    print(f"  오류: {len(stats['errors'])}")
    print(f"  소요 시간: {elapsed:.1f}초")

    if stats["errors"]:
        print("\n[오류 목록 (처음 5개)]")
        for err in stats["errors"][:5]:
            print(f"  {err['tdocNumber']}: {err['error']}")

    if args.dry_run:
        print("\n⚠️ Dry run 모드 - 실제 파일은 수정되지 않았습니다.")
        return 1 if stats["errors"] else 0
    else:
        print("\n메타데이터 업데이트 처리 완료")

    # 3. 결과 저장
    report_path = PARSED_BASE / "metadata_enrich_report.json"
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump({
            "neo4j_metadata_count": len(metadata),
            "stats": {
                "total": stats["total"],
                "updated": stats["updated"],
                "already_complete": stats["already_complete"],
                "not_found": stats["not_found"],
                "error_count": len(stats["errors"])
            },
            "errors": stats["errors"][:20]
        }, f, indent=2, ensure_ascii=False)

    print(f"\n리포트 저장: {report_path}")
    return 1 if stats["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
