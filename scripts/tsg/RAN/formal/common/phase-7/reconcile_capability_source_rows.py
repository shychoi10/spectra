#!/usr/bin/env python3
"""reconcile_capability_source_rows.py — guarded native row reconciliation.

Spec: Phase-7 complete row / stable identity / local selective embedding contract.
Ontology: source-row members and source edition retain separate provenance.
Cycle: source replay → full collection preimage → local encode → exact readback.
배경: auxiliary prose-start extraction mixed neighbouring rows and overlap tails.
사용: --output NEW_DIRECTORY [--apply]; exclusive collection writer window required.
LLM 호출: 없음. Only changed or new bodies use pinned local BAAI/bge-m3.

Collection-wide precommit readback is a writer-freeze guard, not atomic Qdrant
CAS. Rollback accepts only our exact postimages and preserves foreign writes.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import sys

import numpy as np
from qdrant_client import QdrantClient, models

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent), str(ROOT / 'scripts/common')]
import capability_source_rows as native
from reconcile_pptx_search_text import atomic_bytes, atomic_json, encoded, sha, assert_fence, same_point, model_files
from common.embedding_registry import require_local, load_local_tokenizer, embed_local
from common.capability_members import source_members

COLLECTION = 'ran2_ts_capabilities'
ARTIFACT = ROOT / 'vectordb/parsed/ts/RAN2/38.306/capability_rows.json'


def snapshot(client):
    rows, offset = {}, None
    before = client.count(COLLECTION, exact=True).count
    while True:
        points, offset = client.scroll(COLLECTION, limit=200, offset=offset, with_payload=True, with_vectors=True)
        for p in points:
            if str(p.id) in rows:
                raise ValueError('duplicate point while scrolling capability collection')
            rows[str(p.id)] = {'id': p.id, 'payload': p.payload, 'vector': p.vector}
        if offset is None:
            break
    if len(rows) != before or client.count(COLLECTION, exact=True).count != before:
        raise ValueError('capability collection population changed during snapshot')
    return rows


def assert_snapshot(actual, expected):
    if set(actual) != set(expected) or any(not same_point(actual[k], value) for k, value in expected.items()):
        raise ValueError('whole capability payload/vector/identity readback mismatch')


def payload_digest(rows):
    return native.digest(sorted([{'pointId': k, 'chunkId': p['payload']['chunkId'],
        'payloadSHA256': native.digest(p['payload']),
        'bodySHA256': native.sha_bytes(p['payload']['text'].encode())} for k, p in rows.items()], key=lambda r: r['pointId']))


def desired_payload(chunk, old=None):
    payload = deepcopy(old or {})
    cap = deepcopy(payload.get('capability') or {})
    cap.update(chunk['capability'])
    payload.update(chunk)
    payload['capability'] = cap
    if tuple(cap['members']) != source_members(payload):
        raise ValueError('new row member receipt does not bind its source/body')
    return payload


def restore_owned(client, before, desired, attempted, retired_attempted, artifact_images):
    """Restore only byte-equivalent owned postimages; inspect before any rollback write."""
    now = snapshot(client)
    touched = set(attempted) | set(retired_attempted)
    expected_ids = (set(before) | set(attempted)) - set(retired_attempted)
    # A timeout may occur before a mutation commits, so each touched slot accepts
    # only its preimage, its intended postimage, or the intended missing state.
    if set(now) - (set(before) | set(desired)):
        raise ValueError('foreign point IDs prevent owned rollback')
    for key in (set(before) | set(desired)):
        current = now.get(key)
        old, new = before.get(key), desired.get(key)
        if key not in touched:
            if old is None:
                if current is not None:
                    raise ValueError('foreign unattempted addition prevents rollback')
            elif current is None or not same_point(current, old):
                raise ValueError('foreign untouched point prevents rollback')
        elif current is not None and not any(v is not None and same_point(current, v) for v in (old, new)):
            raise ValueError('foreign touched payload/vector prevents rollback')
        elif current is None and old is not None and key not in retired_attempted:
            raise ValueError('unexpected missing existing point prevents rollback')
    for path, old, new in artifact_images:
        current = path.read_bytes() if path.exists() else None
        if current not in (old, new):
            raise ValueError('foreign artifact prevents owned rollback')
    restore = [models.PointStruct(**before[key]) for key in touched if key in before]
    for start in range(0, len(restore), 64):
        client.upsert(COLLECTION, points=restore[start:start + 64], wait=True)
    remove = [int(key) for key in touched if key not in before and key in now]
    if remove:
        client.delete(COLLECTION, points_selector=models.PointIdsList(points=remove), wait=True)
    for path, old, new in artifact_images:
        current = path.read_bytes() if path.exists() else None
        if current == new:
            if old is None:
                path.unlink()
            else:
                atomic_bytes(path, old)
    assert_snapshot(snapshot(client), before)


def reconcile(output, *, apply=False):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    ledger_path = native.ledger_path(ROOT)
    ledger = json.loads(ledger_path.read_text())
    code_paths = [Path(__file__), Path(native.__file__),
        Path(__file__).with_name('capability_source_bootstrap.py'), ledger_path,
        ROOT / ledger['source']['path'], ROOT / 'scripts/tsg/RAN/formal/common/docx_text.py',
        ROOT / 'scripts/tsg/RAN/formal/common/docx_search_styles.py',
        ROOT / 'scripts/tsg/RAN/formal/common/reconcile_pptx_search_text.py',
        ROOT / 'scripts/common/common/capability_members.py',
        ROOT / 'scripts/common/common/chunker.py', ROOT / 'scripts/common/common/embedding_registry.py',
        ROOT / 'scripts/common/common/local_model.py']
    code_paths += [ROOT / p for p in (
        'scripts/tsg/RAN/formal/common/phase-7/p1_1c_extract_capability_rows.py',
        'scripts/common/validation/vdb_auxiliary_provenance.py',
        'scripts/capability/feature-planning/definition_sites.py',
        'scripts/capability/feature-planning/release_registry.py',
        'scripts/capability/feature-planning/check_feature_span_provenance.py',
        'scripts/capability/feature-planning/planning_common.py',
        'scripts/capability/answer/answer_pipeline/audit_answer.py',
        'docs/capability/feature-planning/steps/layer_axis_map.yaml')]
    fences = {str(p.relative_to(ROOT)): sha(p) for p in code_paths}
    report = {'status': 'preflight', 'apply': apply, 'collection': COLLECTION,
        'startedAt': datetime.now(timezone.utc).isoformat(), 'sourceAndCodeFences': fences,
        'writerRequirement': 'exclusive collection writer; whole population precommit guard, not atomic CAS'}
    chunks = native.native_chunks(ROOT)
    import os
    client = QdrantClient(url=os.environ.get('QDRANT_URL', 'http://localhost:6333'), timeout=120)
    collection_existed = client.collection_exists(COLLECTION)
    before = snapshot(client) if collection_existed else {}
    fresh_population = not before
    preimage = output / 'full_collection_preimages.json.gz'
    atomic_bytes(preimage, gzip.compress(encoded(before), mtime=0))
    desired, changes = {}, []
    expected_original = ledger.get('initialPayloadPopulationSHA256')
    initial = payload_digest(before) == expected_original
    expected_desired_ids = {str(native.point_id(c['chunkId'])) for c in chunks}
    retired = set(ledger.get('boundedRetirePointIds', []))
    if initial:
        if set(before) - expected_desired_ids != retired:
            raise ValueError('bounded retirement does not match initial collection scope')
    elif not fresh_population and set(before) != expected_desired_ids:
        raise ValueError('collection differs from initial or reconstructed row population')
    for chunk in chunks:
        key = str(native.point_id(chunk['chunkId']))
        old = before.get(key)
        payload = desired_payload(chunk, old['payload'] if old else None)
        desired[key] = {'id': int(key), 'payload': payload, 'vector': old['vector'] if old else None}
        if old is None or old['payload'] != payload:
            changes.append(key)
        elif not initial:
            vector = np.asarray(old['vector'], dtype=np.float32)
            if vector.shape != (1024,) or not np.isfinite(vector).all() or not np.any(vector):
                raise ValueError('existing reconstructed row vector is invalid')
    if not initial and not fresh_population and changes:
        raise ValueError('foreign payload drift in already reconstructed collection')
    if initial:
        by_id = {str(native.point_id(r['chunkId'])): r for r in ledger['records']}
        for key in set(before) & expected_desired_ids:
            if native.digest(before[key]['payload']) != by_id[key]['legacyPayloadSHA256']:
                raise ValueError('legacy source row no longer matches adjudicated owner')
        for key in retired:
            text = ' '.join(before[key]['payload']['text'].split())
            if not text or not any(text in ' '.join(before[k]['payload']['text'].split()) for k in set(before) - retired):
                raise ValueError('invalid overlap retirement lost its complete retained body coverage')
    artifact_before = ARTIFACT.read_bytes() if ARTIFACT.exists() else None
    artifact_after = encoded({'schema': 1, 'wg': 'RAN2', 'spec': '38.306',
        'source': ledger['source'], 'ledgerSHA256': sha(ledger_path), 'chunks': chunks}) + b'\n'
    atomic_bytes(output / 'canonical_artifact_preimage.json.gz', gzip.compress(artifact_before or b'', mtime=0))
    images = [(ARTIFACT, artifact_before, artifact_after)] if artifact_before != artifact_after else []
    enc = require_local(COLLECTION)
    tokenizer = load_local_tokenizer(enc)
    lengths = [len(tokenizer(desired[k]['payload']['text'], add_special_tokens=True, truncation=False)['input_ids']) for k in changes]
    if any(not 0 < n <= min(enc.max_tokens, 6500) for n in lengths):
        raise ValueError('source row exceeds safe encoder token budget')
    report.update(pointsBefore=len(before), pointsAfter=len(desired), changedOrNewPoints=len(changes),
        freshPopulation=fresh_population, collectionExisted=collection_existed,
        retainedPointIds=len(set(before) & set(desired)), addedPointIds=sorted(set(desired) - set(before)),
        retiredPointIds=sorted(set(before) - set(desired)), maximumEncoderTokensIncludingSpecial=max(lengths, default=0),
        encoderTokensIncludingSpecial=sum(lengths), encoder=asdict(enc), localModelFiles=model_files(enc),
        fullPreimageSHA256=sha(preimage), artifactBeforeSHA256=native.sha_bytes(artifact_before) if artifact_before is not None else None,
        artifactAfterSHA256=native.sha_bytes(artifact_after), sourceRows=len(chunks),
        jointRows=sum(len(c['capability']['members']) > 1 for c in chunks), status='prepared')
    atomic_json(output / 'receipt.json', report)
    assert_fence(fences)
    if not apply:
        return report
    vectors = embed_local(enc, [desired[k]['payload']['text'] for k in changes], batch_size=2) if changes else []
    if len(vectors) != len(changes):
        raise RuntimeError(f'encoder output count mismatch: expected {len(changes)}, got {len(vectors)}')
    for key, value in zip(changes, vectors):
        array = np.asarray(value, dtype=np.float32)
        if array.shape != (enc.dim,) or not np.isfinite(array).all() or abs(float(np.linalg.norm(array)) - 1) > 1e-5:
            raise ValueError('invalid newly encoded source row vector')
        desired[key]['vector'] = array.tolist()
    if any(row['vector'] is None for row in desired.values()):
        raise ValueError('encoder output population mismatch')
    atomic_bytes(output / 'prepared_points.json.gz', gzip.compress(encoded(desired), mtime=0))
    assert_fence(fences)
    if client.collection_exists(COLLECTION) != collection_existed:
        raise ValueError('capability collection existence changed before write')
    if collection_existed:
        assert_snapshot(snapshot(client), before)
    if (ARTIFACT.read_bytes() if ARTIFACT.exists() else None) != artifact_before:
        raise ValueError('canonical artifact changed before write')
    report.update(status='applying', attemptedPointIds=[], retirementAttempted=[])
    atomic_json(output / 'receipt.json', report)
    try:
        if not collection_existed:
            client.create_collection(COLLECTION,
                vectors_config=models.VectorParams(size=enc.dim, distance=models.Distance.COSINE))
            assert_snapshot(snapshot(client), before)
        for start in range(0, len(changes), 32):
            batch = changes[start:start + 32]
            report['attemptedPointIds'] += batch
            atomic_json(output / 'receipt.json', report)
            client.upsert(COLLECTION, points=[models.PointStruct(**desired[k]) for k in batch], wait=True)
        if initial and retired:
            report['retirementAttempted'] = sorted(retired)
            atomic_json(output / 'receipt.json', report)
            client.delete(COLLECTION, points_selector=models.PointIdsList(points=[int(k) for k in retired]), wait=True)
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        if (ARTIFACT.read_bytes() if ARTIFACT.exists() else None) != artifact_before:
            raise ValueError('canonical artifact changed before atomic replacement')
        if images:
            atomic_bytes(ARTIFACT, artifact_after)
        assert_snapshot(snapshot(client), desired)
        if ARTIFACT.read_bytes() != artifact_after:
            raise ValueError('canonical artifact full byte readback mismatch')
        assert_fence(fences)
    except BaseException as error:
        report['error'] = repr(error)
        try:
            if client.collection_exists(COLLECTION):
                restore_owned(client, before, desired, report['attemptedPointIds'], report['retirementAttempted'], images)
            elif report['attemptedPointIds'] or report['retirementAttempted']:
                raise ValueError('capability collection disappeared after attempted writes')
            report['status'] = 'rolled_back_exact_owned_preimages'
            report['createdEmptyCollectionRetained'] = (
                not collection_existed and client.collection_exists(COLLECTION))
        except BaseException as rollback_error:
            report.update(status='failed_preserved_preimages', rollbackError=repr(rollback_error))
        atomic_json(output / 'receipt.json', report)
        raise
    report.update(status='complete', finishedAt=datetime.now(timezone.utc).isoformat(),
        payloadAndFloat32VectorsExactReadBack=len(desired), sourceAndCodeFencePass=True,
        originalSourceWrites=0, primarySectionArtifactWrites=0, Neo4jWrites=0,
        desiredPayloadPopulationSHA256=payload_digest(desired))
    atomic_json(output / 'receipt.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    result = reconcile(args.output, apply=args.apply)
    print(json.dumps({k: result[k] for k in ('status', 'pointsBefore', 'pointsAfter', 'changedOrNewPoints')}))
