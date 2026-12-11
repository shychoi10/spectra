#!/usr/bin/env python3
"""rebind_procedure_presentations.py — refresh exact source display bindings.

Spec: ontology/config/procedure_source_assessments.json and Phase-7 repair plan.
Ontology: retain every assessed unitKind and semantic judgment unchanged.
Cycle: exact old body → source-bound display quote → updated hash/locator journal.
배경: 원문 첨자 복구에 따른 본문 SHA와 정확 인용 위치를 함께 갱신한다.
사용: --prepared POINTS.json.gz --plan REBINDING.json --output NEW_DIR [--apply].
LLM 호출: 없음. Readback uses local Qdrant; no models or new semantic judgments.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path[:0] = [str(ROOT / 'scripts/tsg/RAN/formal/common'), str(ROOT / 'scripts/common')]
from ts_search_presentation import source_info
from procedure_evidence import MANIFEST, assess_source_units
from common.atomic_io import write_json_atomic


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def hs(text):
    return hashlib.sha256(text.encode()).hexdigest()


def rebind(manifest, plan, points):
    """Pure transformation with exact quote/edition/identity preconditions."""
    result = deepcopy(manifest)
    lookup = {(p['collection'], str(p['pointId'])): p for p in points}
    changed = []
    for record in plan['records']:
        index = record['assessmentIndex']
        old = manifest['assessments'][index]
        entry = result['assessments'][index]
        for name in ('wg', 'specNumber', 'sectionNumber', 'procedureName'):
            if old[name] != record[name]:
                raise ValueError('Assessment identity changed')
        if old['unitKind'] != record['priorUnitKind'] or record['sharedReleasePartitionBindings']:
            raise ValueError('Semantic class or release partition requires another review')
        if digest(old['sourceChunks']) != old['sourceSectionTextSha256']:
            raise ValueError('Unknown aggregate source-binding hash algorithm')
        collection = old['wg'].lower() + '_ts_sections'
        bindings = {str(b['pointId']): b for b in record['uniformChangedBindings']}
        seen = set()
        for chunk in entry['sourceChunks']:
            pid = str(chunk['pointId'])
            if pid not in bindings:
                continue
            b = bindings[pid]
            point = lookup[collection, pid]
            payload = point['newPayload']
            if chunk['chunkId'] != b['chunkId'] or chunk['textSha256'] != b['oldBodySHA256']:
                raise ValueError('Assessment chunk preimage changed')
            if payload['chunkId'] != chunk['chunkId'] or sorted(payload['specReleases']) != sorted(chunk['specReleases']):
                raise ValueError('Source chunk identity or release changed')
            text = payload['text']
            if hs(text) != b['proposedBodySHA256'] or point['oldBodySHA256'] != b['oldBodySHA256']:
                raise ValueError('Prepared body differs from source-reviewed binding')
            chunk['textSha256'] = hs(text)
            seen.add(pid)
        if seen != set(bindings):
            raise ValueError('Incomplete source chunk binding population')
        q = record['quoteRebinding']
        if hs(old['sourceQuote']) != q['originalQuoteSHA256'] or old['sourceQuoteLocator'] != q['sourceQuoteLocator']:
            raise ValueError('Original quotation changed')
        if q['status'] != 'quoted_point_unchanged_by_uniform_proposal':
            pid = str(old['sourceQuoteLocator']['pointId'])
            body = lookup[collection, pid]['newPayload']['text']
            candidate = q.get('candidateQuote', old['sourceQuote'])
            if q['status'] == 'exact_role_projected_quote_available_for_review':
                plain, _, _ = source_info(candidate)
                if plain != old['sourceQuote'] or hs(candidate) != q['candidateQuoteSHA256']:
                    raise ValueError('Display-only quotation would change original words')
            elif q['status'] != 'original_quote_remains_exact_in_changed_body':
                raise ValueError('Quotation requires a source semantic review')
            start, end = q['newStartChar'], q['newEndChar']
            if body[start:end] != candidate or body.count(candidate) != q['actualNewOccurrences']:
                raise ValueError('Replacement quotation is not its exact actual body span')
            entry['sourceQuote'] = candidate
            entry['sourceQuoteLocator'].update(startChar=start, endChar=end)
        entry['sourceSectionTextSha256'] = digest(entry['sourceChunks'])
        allowed = {'sourceChunks', 'sourceSectionTextSha256', 'sourceQuote', 'sourceQuoteLocator'}
        if {k: v for k, v in old.items() if k not in allowed} != {k: v for k, v in entry.items() if k not in allowed}:
            raise ValueError('Semantic judgment or provenance changed')
        changed.append({'assessmentIndex': index, 'changedSourceChunks': len(seen), 'quotation': q['status']})
    return result, changed


def verify(manifest_path):
    from qdrant_client import QdrantClient
    client = QdrantClient(host='localhost', port=6333, grpc_port=6334, prefer_grpc=True, timeout=120)
    try:
        manifest = json.loads(manifest_path.read_text())
        counts = {}
        for wg in sorted({e['wg'] for e in manifest['assessments']}):
            entries = [e for e in manifest['assessments'] if e['wg'] == wg]
            ids = sorted({int(c['pointId']) for e in entries for c in e['sourceChunks']})
            payloads = []
            for start in range(0, len(ids), 100):
                points = client.retrieve(wg.lower() + '_ts_sections', ids=ids[start:start + 100], with_vectors=False, with_payload=True)
                payloads.extend(p.payload for p in points)
            if len(payloads) != len(ids):
                raise ValueError('Actual assessment source population incomplete')
            assessed = list(assess_source_units(payloads, wg, manifest_path))
            if len(assessed) != len(entries) or any(a['unitKind'] == 'pending' for a in assessed):
                raise ValueError('Assessment expected/observed source-set gate failed')
            counts[wg] = {'sourceChunks': len(ids), 'sourceUnits': len(assessed)}
        return counts
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared', required=True, type=Path)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    original = MANIFEST.read_bytes()
    before = json.loads(original)
    plan_raw = args.plan.read_bytes()
    prepared_raw = args.prepared.read_bytes()
    plan = json.loads(plan_raw)
    points = json.loads(gzip.decompress(prepared_raw))
    after, changes = rebind(before, plan, points)
    after_raw = json.dumps(after, ensure_ascii=False, indent=2).encode() + b'\n'
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'manifest.before.json.gz').write_bytes(gzip.compress(original, mtime=0))
    (args.output / 'manifest.after.json.gz').write_bytes(gzip.compress(after_raw, mtime=0))
    receipt = {'status': 'prepared', 'changes': changes, 'semanticJudgmentsPreserved': True,
               'beforeSHA256': hashlib.sha256(original).hexdigest(), 'afterSHA256': hashlib.sha256(after_raw).hexdigest(),
               'planSHA256': hashlib.sha256(plan_raw).hexdigest(), 'preparedFileSHA256': hashlib.sha256(prepared_raw).hexdigest()}
    if args.apply:
        # Exact source-set verification precedes publication of the manifest.
        staged = args.output / 'manifest.staged.json'; staged.write_bytes(after_raw)
        receipt['liveSourceVerification'] = verify(staged)
        if MANIFEST.read_bytes() != original:
            raise ValueError('Assessment manifest changed after preparation')
        write_json_atomic(MANIFEST, after)
        staged.unlink()
        receipt['status'] = 'complete'
    (args.output / 'receipt.json').write_bytes(encoded(receipt) + b'\n')
    print(receipt['status'], len(changes), 'assessment bindings; semantic classifications preserved', flush=True)


if __name__ == '__main__':
    main()
