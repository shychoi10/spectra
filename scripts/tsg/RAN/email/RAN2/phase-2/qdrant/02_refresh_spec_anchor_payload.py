#!/usr/bin/env python3
"""02_refresh_spec_anchor_payload.py — E층(이메일 심의) RAN2 Qdrant 청크 payload specAnchors 재동기 (E-2 / S3)

Spec: docs/tsg/RAN/email/RAN2/phase-2/design-spec/email_vdb_specs.md (§5.2 payload — specAnchors 는 스레드-수준
      D-앵커를 그 스레드 모든 청크로 denormalize 한 값)
Ontology: (VDB 단계 — TTL 무관)
Cycle: email-layer E-2 / S3
배경: E-0 정규 레코드(corpus/tsg/RAN/email/RAN2/threads.jsonl)의 spec_anchors 가 갱신되면(정규화기
      part-suffix 보존 정규형) 청크 payload 의 specAnchors 만 그 값에 재동기한다. 벡터·본문·다른 payload
      필드는 건드리지 않는다(payload-only set_payload → 재임베딩 0, point 수 불변). 스레드 단위로
      threadKey 필터 set_payload 를 호출하므로 청크 수와 무관하게 idempotent 하다.
      완료 게이트: 전 point 재스캔에서 payload specAnchors == threads.jsonl spec_anchors 불일치 0.
사용: python3 scripts/tsg/RAN/email/RAN2/phase-2/qdrant/02_refresh_spec_anchor_payload.py [--dry-run]
      --dry-run : 차이만 집계하고 set_payload 는 호출하지 않는다.
                  보고서는 .dryrun.json 경로에 저장한다.
LLM 호출: 없음.
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
from contextlib import closing
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(_ROOT / "scripts/tsg/RAN/email/common/phase-2"))
from spec_anchor_payload import (read_target_anchors, mismatched_threads,
                                 same_population, scan_anchor_population)
sys.path.insert(0, str(_ROOT / "scripts/common"))
from common.atomic_io import write_json_atomic
JSONL = _ROOT / "data/corpus/tsg/RAN/email/RAN2/threads.jsonl"
REPORT = _ROOT / "logs/tsg/RAN/email/audit/spec_anchor_payload_refresh_RAN2.json"

COLLECTION = "ran2_email_chunks"
QDRANT_HOST = "localhost"
QDRANT_PORT = 6333
SCROLL_BATCH = 4_000


def target_anchors() -> dict[str, list[str]]:
    """정규 spec_anchors를 검사하고 threadKey별로 모은다."""
    return read_target_anchors(JSONL, expected_wg="RAN2")


def scan_collection(client) -> tuple[dict[str, dict], int]:
    """전체 point의 건수·신원·payload와 페이지 연속성을 검사한다."""
    return scan_anchor_population(client, collection=COLLECTION, batch=SCROLL_BATCH)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    want = target_anchors()

    from qdrant_client import QdrantClient
    from qdrant_client.http import models
    client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)

    with closing(client):
        t0 = time.time()
        print(f"threads.jsonl: threads={len(want):,} with_anchors={sum(1 for v in want.values() if v):,}")

        per_thread, scanned = scan_collection(client)
        print(f"{COLLECTION}: points_scanned={scanned:,} threads_in_collection={len(per_thread):,}")

        if not scanned:
            print("  [FAIL] 컬렉션에 검사할 point가 없다. E-2 적재를 확인한다")
            return 1

        unknown = sorted((tk for tk in per_thread if tk not in want), key=str)      # 컬렉션에만 있는 스레드(있으면 결함)
        stale = [tk for tk, slot in per_thread.items() if tk in want
                 and slot["variants"] != {tuple(want[tk])}]
        stale_points = sum(per_thread[tk]["points"] for tk in stale)
        print(f"stale threads={len(stale):,} (points={stale_points:,}) unknown_threads={len(unknown):,}")
        if unknown:
            print(f"  [FAIL] 컬렉션에만 존재하는 threadKey {len(unknown)}건 — 예: {unknown[:3]}")
            return 1

        updated = 0
        if not args.dry_run:
            for i, tk in enumerate(stale, 1):
                client.set_payload(
                    collection_name=COLLECTION,
                    payload={"specAnchors": want[tk]},
                    points=models.Filter(must=[models.FieldCondition(
                        key="threadKey", match=models.MatchValue(value=tk))]),
                    wait=True)
                updated += 1
                if i % 500 == 0:
                    print(f"  set_payload {i:,}/{len(stale):,}")

            # 완료 게이트: 재스캔 → 불일치 0
            per_thread2, scanned2 = scan_collection(client)
            mismatch = mismatched_threads(per_thread2, want)
            print(f"re-scan: points={scanned2:,} mismatched_threads={len(mismatch):,}")
            if scanned2 != scanned or not same_population(per_thread, per_thread2) or mismatch:
                print(f"  [FAIL] points {scanned:,}→{scanned2:,}, mismatched={len(mismatch):,} 예: {mismatch[:3]}")
                return 1

        report = {
            "collection": COLLECTION, "dry_run": args.dry_run,
            "points_scanned": scanned, "threads_in_collection": len(per_thread),
            "threads_in_jsonl": len(want), "stale_threads": len(stale), "stale_points": stale_points,
            "threads_updated": updated, "unknown_threads": len(unknown),
            "elapsed_s": round(time.time() - t0, 1),
        }
        report_path = REPORT.with_name(REPORT.stem + ".dryrun" + REPORT.suffix) if args.dry_run else REPORT
        report_path.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(report_path, report)
        print(f"[written] {report_path.relative_to(_ROOT)}")
        print("RESULT: " + ("DRY-RUN" if args.dry_run else "PASS"))
        return 0


if __name__ == "__main__":
    sys.exit(main())
