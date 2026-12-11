#!/usr/bin/env python3
"""원문 검토 결과를 따르는 RAN1~3 Procedure 검색 메타데이터 분류.

Spec: docs/common/process/spectra_operations_rulebook.md §3–4.
Ontology: Procedure is an edition-bound individual protocol action plan.
Cycle: complete source chunks → reviewed assessment → guarded metadata/readback.
배경: 제목의 procedure나 pseudo-code는 메시지·모듈·절차 모음을 확정하지 못합니다.
사용: python3 -B classify_procedures.py [--dry-run | --apply] [--out JOURNAL.json]
LLM 호출: none. 기본 조회는 읽기만 하며, --apply는 복구 사본을 먼저 보존합니다.
"""

from __future__ import annotations

__version__ = "3.0.0"

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchAny

_SCRIPTS_COMMON = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"
sys.path.insert(0, str(_SCRIPTS_COMMON))
sys.path.insert(0, str(_SCRIPTS_COMMON / "ontology"))
from common.atomic_io import write_text_atomic
from common import review_artifacts
from procedure_evidence import MANIFEST, ROOT, assess_source_units

PROCEDURE_SPECS = {
    "ran1_ts_sections": ["38.211", "38.212", "38.213", "38.214", "38.215", "38.291"],
    "ran2_ts_sections": ["38.300", "38.305", "38.321", "38.322", "38.323", "38.331", "38.355"],
    "ran3_ts_sections": ["38.401", "38.410", "38.413", "38.420", "38.423",
                          "38.460", "38.463", "38.470", "38.473"],
}

def find_v2_procedure_chunks(qc: QdrantClient, collection: str, specs: list[str]) -> tuple[list, list]:
    """Compatibility API: existing/new IDs supported by unchanged source receipts."""
    if collection not in PROCEDURE_SPECS:
        raise ValueError('Unknown Procedure collection: ' + collection)
    wg = collection.split('_', 1)[0].upper()
    already = []
    new = []
    offset = None
    points = {}
    while True:
        flt = Filter(must=[FieldCondition(key="specNumber", match=MatchAny(any=specs))])
        batch, offset = qc.scroll(
            collection_name=collection,
            scroll_filter=flt,
            limit=500,
            with_payload=True,
            with_vectors=False,
            offset=offset,
        )
        for point in batch:
            if point.id in points:
                raise ValueError('Duplicate source point while scanning Procedure inputs')
            points[point.id] = point
        if offset is None: break
    by_payload = {id(point.payload): point for point in points.values()}
    for unit in assess_source_units([p.payload for p in points.values()], wg):
        if unit['unitKind'] != 'individual_protocol_procedure':
            continue
        if len(unit['chunks']) != len(unit['assessment']['sourceChunks']):
            # Equal signature sets also need equal multiplicity: an additional
            # point carrying the same chunk must not acquire a reviewed label.
            continue
        for payload in unit['chunks']:
            point = by_payload[id(payload)]
            (already if payload.get('classType') == 'Procedure' else new).append(point.id)
    return already, new


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(qc, collection, ids):
    result = {}
    for start in range(0, len(ids), 64):
        for point in qc.retrieve(collection, ids=ids[start:start+64], with_payload=True, with_vectors=True):
            if point.id in result or point.vector is None:
                raise ValueError('Missing vector or duplicate source preimage')
            result[point.id] = copy.deepcopy(dict(id=point.id, payload=point.payload, vector=point.vector))
    if set(result) != set(ids):
        raise ValueError('Source point disappeared before Procedure classification')
    return result


def apply_reviewed(qc, collection, specs, ids, journal_path):
    """Keep full preimages and permit only the currently reviewed positive subset."""
    if not ids:
        return 0
    if journal_path.exists():
        raise ValueError('Use a new Procedure metadata journal path')
    manifest_sha = _sha(MANIFEST)
    _, approved = find_v2_procedure_chunks(qc, collection, specs)
    if set(ids) != set(approved):
        raise ValueError('Reviewed Procedure source population changed before apply')
    before = _snapshot(qc, collection, ids)
    report = dict(status='prepared', collection=collection,
        manifestPath=str(MANIFEST.relative_to(ROOT)), manifestSha256=manifest_sha,
        before=list(before.values()), writtenPointIds=[])
    journal_path.parent.mkdir(parents=True, exist_ok=True)

    def save():
        write_text_atomic(journal_path, json.dumps(report, ensure_ascii=False, indent=2)+'\n')
        descriptor = os.open(journal_path.parent, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    save()
    try:
        for start in range(0, len(ids), 64):
            selected = ids[start:start+64]
            if _sha(MANIFEST) != manifest_sha or _snapshot(qc, collection, selected) != {i:before[i] for i in selected}:
                raise ValueError('Procedure manifest or full source point preimage changed')
            # A selected point can stay unchanged while another chunk of its
            # source unit is added, removed or edited. Reassess the complete
            # edition-bound units immediately before each metadata write.
            existing, pending = find_v2_procedure_chunks(qc, collection, specs)
            if not set(ids).issubset(set(existing) | set(pending)):
                raise ValueError('Complete reviewed source unit changed before apply')
            report['inFlightPointIds'] = selected; save()
            qc.set_payload(collection_name=collection, payload={'classType':'Procedure'}, points=selected, wait=True)
            report['writtenPointIds'].extend(selected)
            report['inFlightPointIds'] = []
            save()
        after = _snapshot(qc, collection, ids)
        expected = {i:{**row, 'payload':{**row['payload'], 'classType':'Procedure'}} for i,row in before.items()}
        if after != expected or _sha(MANIFEST) != manifest_sha:
            raise ValueError('Procedure metadata exact readback or manifest fence failed')
        confirmed, _ = find_v2_procedure_chunks(qc, collection, specs)
        if not set(ids).issubset(confirmed):
            raise ValueError('Procedure source receipt changed during classification')
        report.update(status='complete', after=list(after.values()), bodyIdentityVectorOrOtherPropertyChanges=0)
        save()
    except Exception as error:
        # Qdrant metadata writes are not a multi-call transaction. Restore only
        # our exact postimages, including an uncertain in-flight batch; a later
        # writer's changed payload/vector must retain its own recovery boundary.
        attempted = list(dict.fromkeys(report['writtenPointIds'] + report.get('inFlightPointIds', [])))
        report.update(status='failed', error=str(error), rollbackRestoredPointIds=[], rollbackSkippedPointIds=[])
        save()
        for point_id in attempted:
            try:
                current = _snapshot(qc, collection, [point_id])[point_id]
                original = before[point_id]
                if current == original:
                    continue
                expected = {**original, 'payload':{**original['payload'], 'classType':'Procedure'}}
                if current != expected:
                    report['rollbackSkippedPointIds'].append(point_id)
                    continue
                report['rollbackInFlightPointId'] = point_id; save()
                if 'classType' in original['payload']:
                    qc.set_payload(collection_name=collection,
                        payload={'classType':original['payload']['classType']}, points=[point_id], wait=True)
                else:
                    qc.delete_payload(collection_name=collection, keys=['classType'], points=[point_id], wait=True)
                if _snapshot(qc, collection, [point_id])[point_id] != original:
                    raise ValueError('Procedure metadata rollback exact readback failed')
                report['rollbackRestoredPointIds'].append(point_id)
                report.pop('rollbackInFlightPointId', None)
                save()
            except Exception as rollback_error:
                report.setdefault('rollbackErrors', []).append(dict(pointId=point_id,error=str(rollback_error)))
                save()
        report['rollbackState'] = 'requires_review' if report['rollbackSkippedPointIds'] or report.get('rollbackErrors') else 'complete'
        save()
        raise
    return len(ids)


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    ap.add_argument('--out', type=Path, help='New retained journal prefix for --apply')
    args = ap.parse_args()

    qc = QdrantClient(host="localhost", port=6333)
    try:

        print("=" * 78)
        print("Procedure 분류: 원문·제목·판본 전체가 일치하는 개별 절차 판정")
        print("=" * 78)

        total_already = 0
        total_new = 0
        for coll, specs in PROCEDURE_SPECS.items():
            already, new = find_v2_procedure_chunks(qc, coll, specs)
            total_already += len(already)
            total_new += len(new)
            print(f"\n[{coll}]")
            print(f"  Reviewed Procedure (existing): {len(already)}")
            print(f"  Reviewed Procedure (new): {len(new)}")

            if args.apply and new:
                if args.out:
                    path = args.out.with_name(args.out.stem+'_'+coll+'.json')
                else:
                    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
                    directory = review_artifacts.review_run(ROOT, 'procedure-metadata', stamp,
                                                             coll.split('_', 1)[0].upper())
                    path = directory / 'journal.json'
                applied = apply_reviewed(qc, coll, specs, new, path)
                print(f"  Applied and read back: {applied}; journal: {path}")

        print("\n[Summary]")
        print(f"  Reviewed Procedure (existing): {total_already}")
        print(f"  Reviewed Procedure (new): {total_new}")
        print(f"  Reviewed source points: {total_already + total_new}")
        if not args.apply:
            print("\n[DRY RUN] --apply 미사용. 실제 SET 안 함.")

        sys.exit(0)

    finally:
        qc.close()


if __name__ == "__main__":
    main()
