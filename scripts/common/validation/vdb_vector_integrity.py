#!/usr/bin/env python3
"""vdb_vector_integrity.py — 선택한 컬렉션의 모든 밀집 벡터 성분을 검사한다.

Spec: 공통 임베딩 레지스트리와 Qdrant 컬렉션의 공간 정의.
Ontology: 벡터의 수치 검사는 원문 의미와 검색 관련성 검사와 구분한다.
Cycle: gRPC로 전체 포인트를 읽고 ID 중복·누락과 벡터 성분을 검사해 결과를 저장한다.
배경: 모든 성분을 읽어 유한한 값인지, 전체가 0인 벡터가 있는지 확인한다.
사용: python3 -B scripts/common/validation/vdb_vector_integrity.py --out PATH [--exclude COLLECTION ...]
LLM 호출: 없음. DB 조회는 기본적으로 두 작업자가 수행한다.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.grpc import points_pb2 as pb

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/common'))
from common.atomic_io import write_text_atomic  # noqa: E402
from common.embedding_registry import encoder_for  # noqa: E402


def vector_issues(vector, dimension):
    if len(vector) != dimension:
        return 'dimension'
    array = np.asarray(vector, dtype=np.float32)
    if not np.isfinite(array).all():
        return 'nonfinite'
    if not np.any(array != 0):
        return 'zero'
    return None


def audit_collection(name, *, client=None, limit=2048):
    owns_client = client is None
    if owns_client:
        client = QdrantClient(host='localhost', port=6333, grpc_port=6334,
                              prefer_grpc=True, timeout=120)
    try:
        return _audit_collection(name, client=client, limit=limit)
    finally:
        if owns_client:
            client.close()


def _audit_collection(name, *, client, limit):
    started = time.monotonic()
    info = client.get_collection(name)
    encoder = encoder_for(name)
    space = info.config.params.vectors
    if isinstance(space, dict) or space.size != encoder.dim or str(space.distance).casefold() != 'cosine':
        raise ValueError('Collection space differs from the declared encoder: ' + name)
    before = client.count(name, exact=True).count
    ids, offset = set(), None
    issues, examples = {}, []
    norm_min, norm_max = None, None
    while True:
        request = pb.ScrollPoints(collection_name=name, limit=limit,
                                  with_payload=pb.WithPayloadSelector(enable=False),
                                  with_vectors=pb.WithVectorsSelector(enable=True))
        if offset is not None:
            request.offset.CopyFrom(offset)
        response = client.grpc_points.Scroll(request, timeout=120)
        for point in response.result:
            kind = point.id.WhichOneof('point_id_options')
            if kind not in ('num', 'uuid'):
                raise ValueError('Scroll returned an untyped point ID')
            identity = (kind, getattr(point.id, kind))
            if identity in ids:
                raise ValueError('Scroll repeated a point ID: ' + name)
            ids.add(identity)
            vector_kind = point.vectors.WhichOneof('vectors_options')
            reason = ('unexpected_vector_kind' if vector_kind != 'vector'
                      else vector_issues(point.vectors.vector.data, encoder.dim))
            if reason:
                issues[reason] = issues.get(reason, 0) + 1
                if len(examples) < 20:
                    examples.append(dict(pointId=str(identity[1]), issue=reason))
            else:
                values = np.asarray(point.vectors.vector.data, dtype=np.float64)
                norm = float(np.linalg.norm(values))
                norm_min = norm if norm_min is None else min(norm_min, norm)
                norm_max = norm if norm_max is None else max(norm_max, norm)
        if not response.HasField('next_page_offset'):
            break
        if not response.result or response.next_page_offset == offset:
            raise ValueError('Nonprogressing vector scroll: ' + name)
        offset = response.next_page_offset
    after = client.count(name, exact=True).count
    after_space = client.get_collection(name).config.params.vectors
    if before != after or len(ids) != before or after_space != space:
        raise ValueError(f'Collection generation changed or coverage was incomplete: {name}: '
                         f'{before}/{len(ids)}/{after}')
    digest = hashlib.sha256()
    for kind, value in sorted(ids):
        digest.update(json.dumps([kind, value], separators=(',', ':')).encode() + b'\n')
    return dict(collection=name, checkedAt=datetime.now(timezone.utc).isoformat(),
                points=before, uniqueIds=len(ids), pointIdsSha256=digest.hexdigest(),
                dimension=encoder.dim, distance=str(space.distance),
                observedEncoderKey=encoder.key, vectorIssues=issues, examples=examples,
                normMinimum=norm_min, normMaximum=norm_max,
                elapsedSeconds=round(time.monotonic() - started, 3), passed=not issues)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--exclude', action='append', default=[])
    parser.add_argument('--collection', action='append')
    parser.add_argument('--workers', type=int, choices=(1, 2), default=2)
    args = parser.parse_args(argv)
    client = QdrantClient(host='localhost', port=6333, grpc_port=6334, prefer_grpc=True, timeout=120)
    try:
        available = sorted(c.name for c in client.get_collections().collections)
    finally:
        client.close()
    names = sorted(set(args.collection or available) - set(args.exclude))
    if not names or set(names) - set(available):
        raise ValueError('Select existing, nonempty collection names')
    report = dict(scope='Every vector component and exact unique point coverage in selected collections; '
                       'per-collection read intervals, no atomic multi-collection snapshot; '
                       'declared encoder space, not historical per-point model attribution.',
                  selectedCollections=names, collections={}, errors={}, status='running')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(audit_collection, name): name for name in names}
        for future in as_completed(futures):
            name = futures[future]
            try:
                result = future.result()
                report['collections'][name] = result
                print(json.dumps({k: result[k] for k in ('collection', 'points', 'passed', 'elapsedSeconds')}), flush=True)
            except Exception as error:
                report['errors'][name] = str(error)
                print(json.dumps(dict(collection=name, error=str(error))), flush=True)
            write_text_atomic(args.out, json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    report['status'] = 'complete'
    report['passed'] = not report['errors'] and all(r['passed'] for r in report['collections'].values())
    report['pointsChecked'] = sum(r['points'] for r in report['collections'].values())
    write_text_atomic(args.out, json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
