#!/usr/bin/env python3
"""reconcile_tdoc_body_source_metadata.py — project dual metadata without changing bodies.

Spec: SHA-bound per-view cover ledger and retained Phase-6/8 artifacts/payloads.
Ontology: registered document facts and source-cover facts retain separate provenance.
Cycle: evidence preflight → full byte/point preimages → payload-only update → exact readback.
배경: body search displays actual cover titles alongside preserved registration metadata.
사용: --wg RAN4 --out receipt.json [--apply | --resume]; writers must be frozen.
LLM 호출: none. No embedding, vector upsert, source edit or Neo4j write.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/common'))
from common import axis, review_artifacts
COMMON = axis.tree_path('scripts', tsg='RAN', wg='common', root=ROOT)
sys.path.insert(1, str(COMMON))
import json_stream
from common.atomic_io import write_text_atomic
from document_decision_storage import durable_json
from tdoc_body_source_metadata import OVERLAY_KEYS, canonical, overlays, overlay_payload, sha, source_inputs
from reconcile_tdoc_source_metadata import backup, full_points, remaining_payload_groups
from qdrant_client import QdrantClient


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def project_cr_file(path, projections, output=None):
    """Preserve every top-level value and ordered body/identity/unknown-field value."""
    projected, protected, top = hashlib.sha256(), hashlib.sha256(), hashlib.sha256()
    counts, bodies, changes, seen = {}, {}, 0, set()
    writer = output.open('x', encoding='utf-8') if output is not None else None
    try:
        with path.open(encoding='utf-8') as stream:
            reader = json_stream._Reader(stream); reader.expect('{'); first = True
            if writer: writer.write('{')
            while reader.peek() != '}':
                if not first: reader.expect(',')
                key = reader.value(); reader.expect(':')
                if not isinstance(key, str) or key in seen:
                    raise ValueError('Invalid/duplicate artifact top-level key')
                seen.add(key)
                if writer:
                    if not first: writer.write(',')
                    json.dump(key, writer); writer.write(':')
                first = False
                if key != 'chunks':
                    value = reader.value(); top.update(canonical([key, value]))
                    if writer: json.dump(value, writer, ensure_ascii=False)
                    continue
                reader.expect('['); row_first = True
                if writer: writer.write('[')
                while reader.peek() != ']':
                    if not row_first: reader.expect(',')
                    original = reader.value(); target = original.get('tdocNumber')
                    after = overlay_payload(original, projections[target]) if target in projections else original
                    if target in projections:
                        counts[target] = counts.get(target, 0) + 1
                        bodies.setdefault(target, []).append(digest(original.get('text', original.get('content'))))
                    changes += after != original
                    protected.update(canonical({k: v for k, v in original.items() if k not in OVERLAY_KEYS}
                                               if target in projections else original) + b'\n')
                    projected.update(canonical(after) + b'\n')
                    if writer:
                        if not row_first: writer.write(',')
                        json.dump(after, writer, ensure_ascii=False)
                    row_first = False
                reader.expect(']')
                if writer: writer.write(']')
            reader.expect('}')
            if reader.peek() or 'chunks' not in seen:
                raise ValueError('Incomplete CR artifact')
            if writer:
                writer.write('}\n'); writer.flush(); os.fsync(writer.fileno())
    finally:
        if writer: writer.close()
    return dict(targetCounts=counts, targetBodies={k: sorted(v) for k, v in bodies.items()}, changedRows=changes, projectedRowsSha256=projected.hexdigest(),
                protectedRowsSha256=protected.hexdigest(), topLevelValuesSha256=top.hexdigest())


def fence(inputs):
    for relative, value in inputs.items():
        try:
            review_artifacts.resolve_recorded_path(ROOT, relative, value)
        except (OSError, ValueError) as error:
            raise ValueError('Source/contract generation changed: ' + relative) from error


def apply_payloads(client, journal, out):
    try:
        preimage = review_artifacts.resolve_recorded_path(ROOT, journal['pointPreimage']['path'],
                                                          journal['pointPreimage']['sha256'])
    except (OSError, ValueError) as error:
        raise ValueError('Full point preimage changed') from error
    before = json.loads(gzip.decompress(preimage.read_bytes()))
    for name, entry in journal['collections'].items():
        targets = set(journal['projections'][entry['view']])
        current = full_points(client, name, targets) if targets else []
        groups = remaining_payload_groups(before[name], current, entry['updates'])
        for group in groups:
            fence(journal['sourceFences'])
            # Only these explicit point IDs receive metadata; vectors are never sent.
            client.set_payload(name, group['delta'], group['ids'], wait=True)
        got = full_points(client, name, targets) if targets else []
        if remaining_payload_groups(before[name], got, entry['updates']):
            raise ValueError('Desired metadata readback incomplete')
        if client.count(name, exact=True).count != entry['collectionCountBefore']:
            raise ValueError('Collection cardinality changed')
        entry.update(afterPointsSha256=digest(got), exactPayloadVectorReadback=True)
        durable_json(out, journal)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wg', choices=('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'), required=True)
    parser.add_argument('--out', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(); mode.add_argument('--apply', action='store_true'); mode.add_argument('--resume', action='store_true')
    args = parser.parse_args(argv)
    # Full preimage references use repository-relative paths; normalize CLI
    # destinations before passing them to the maintained backup helper.
    args.out = args.out.resolve()
    if not args.out.is_relative_to(ROOT):
        raise ValueError('Retained reconciliation receipts must be inside the repository')
    client = QdrantClient(host='localhost', port=6333, grpc_port=6334, prefer_grpc=True, timeout=120)
    try:
        return reconcile(client, args)
    finally:
        client.close()


def reconcile(client, args):
    """Reconcile the selected WG using a caller-owned service connection."""
    if args.resume:
        journal = json.loads(args.out.read_text())
        if journal['wg'] != args.wg or journal['status'] not in ('artifacts_applied', 'payloads_applying', 'complete'):
            raise ValueError('Resume requires completed artifact projections and retained point preimages')
        fence(journal['sourceFences'])
        for entry in journal['files']:
            try:
                review_artifacts.resolve_recorded_path(ROOT, entry['path'], entry['afterSha256'])
            except (OSError, ValueError) as error:
                raise ValueError('Applied artifact changed before resume') from error
        journal['status'] = 'payloads_applying'; durable_json(args.out, journal)
        apply_payloads(client, journal, args.out)
        journal['status'] = 'complete'; fence(journal['sourceFences']); durable_json(args.out, journal)
        print(json.dumps(dict(status='complete', resumed=True))); return 0
    inputs = source_inputs(ROOT, args.wg)
    inputs[Path(__file__).relative_to(ROOT).as_posix()] = sha(Path(__file__))
    helper = Path(review_artifacts.__file__)
    inputs[helper.relative_to(ROOT).as_posix()] = sha(helper)
    for module in ('reconcile_tdoc_source_metadata.py', 'decision_disposition.py'):
        path = COMMON / module; inputs[path.relative_to(ROOT).as_posix()] = sha(path)
    projections = {view: overlays(ROOT, args.wg, view) for view in ('tdoc', 'cr')}
    journal = dict(schema=1, wg=args.wg, status='planned', sourceFences=inputs, projections=projections,
        scope='Metadata-only: registered facts preserved, cover title displayed; explicit per-view source provenance. Bodies, IDs, ordering, vectors and all unknown fields are preserved.', files=[], collections={})
    file_proposals = []; expected_bodies = {'tdoc': {}, 'cr': {}}
    for target, projection in projections['tdoc'].items():
        paths = list((ROOT / f'vectordb/parsed/tdocs/{args.wg}').glob('*/' + target + '/chunks.json'))
        if len(paths) != 1:
            raise ValueError('Expected one indexed artifact for reviewed source body: ' + target)
        for path in paths:
            before = json.loads(path.read_text()); after = copy.deepcopy(before)
            expected_bodies['tdoc'][target] = sorted(digest(c['content']) for c in before['chunks'])
            after['metadata'] = overlay_payload(before['metadata'], projection)
            if after != before:
                file_proposals.append((path, after))
                journal['files'].append(dict(path=path.relative_to(ROOT).as_posix(), beforeSha256=sha(path), afterSha256=None))
    crpath = ROOT / f'vectordb/parsed/cr/{args.wg}/{args.wg.lower()}_cr_chunks.json'
    cr = project_cr_file(crpath, projections['cr']) if projections['cr'] else None
    if cr:
        expected_bodies['cr'] = cr['targetBodies']
    if cr and cr['changedRows']:
        file_proposals.append((crpath, None))
        journal['files'].append(dict(path=crpath.relative_to(ROOT).as_posix(), beforeSha256=sha(crpath), afterSha256=None, projection=cr))
    before_points = {}
    for view in ('tdoc', 'cr'):
        name = args.wg.lower() + '_' + view + '_chunks'; points = full_points(client, name, set(projections[view])) if projections[view] else []
        before_points[name] = points; updates = []
        observed = {target: [] for target in projections[view]}
        for point in points:
            observed[point['payload']['tdocNumber']].append(digest(point['payload'].get('text', point['payload'].get('content'))))
        if {k: sorted(v) for k, v in observed.items()} != expected_bodies[view]:
            raise ValueError('Reviewed artifact and live source body multisets differ: ' + name)
        for point in points:
            target = point['payload']['tdocNumber']; after = overlay_payload(point['payload'], projections[view][target])
            if after != point['payload']:
                delta = {k: v for k, v in after.items() if k in OVERLAY_KEYS}
                updates.append(dict(id=point['id'], delta=delta, afterPayload=after))
        journal['collections'][name] = dict(view=view, points=len(points), collectionCountBefore=client.count(name, exact=True).count,
            beforePointsSha256=digest(points), updates=updates)
    fence(inputs)
    if not args.apply:
        durable_json(args.out, journal)
        print(json.dumps(dict(status='planned', files=len(file_proposals), pointUpdates=sum(len(c['updates']) for c in journal['collections'].values())))); return 0
    directory = args.out.with_suffix('')
    directory.mkdir(parents=True, exist_ok=False)
    for path, _ in file_proposals:
        entry = next(e for e in journal['files'] if e['path'] == path.relative_to(ROOT).as_posix())
        entry['preimage'] = backup(path, directory)
    preimage = directory / 'full-points.json.gz'
    with gzip.open(preimage, 'xb') as stream:
        stream.write(canonical(before_points))
    with preimage.open('rb') as stream: os.fsync(stream.fileno())
    journal['pointPreimage'] = dict(path=preimage.relative_to(ROOT).as_posix(), sha256=sha(preimage))
    journal['status'] = 'artifacts_applying'; durable_json(args.out, journal)
    # Writers must be frozen: SHA check plus rename is not an atomic compare-and-swap.
    for path, after in file_proposals:
        entry = next(e for e in journal['files'] if e['path'] == path.relative_to(ROOT).as_posix())
        fence(inputs)
        if sha(path) != entry['beforeSha256']:
            raise ValueError('Artifact preimage generation changed')
        if after is None:
            temp = path.with_name(path.name + '.body-source-metadata.tmp')
            try:
                got = project_cr_file(path, projections['cr'], temp)
                check = project_cr_file(temp, projections['cr'])
                if got != entry['projection'] or check['changedRows'] or any(check[k] != got[k] for k in ('projectedRowsSha256', 'protectedRowsSha256', 'topLevelValuesSha256')):
                    raise ValueError('CR artifact projection readback changed bodies or values')
                if sha(path) != entry['beforeSha256']: raise ValueError('CR artifact changed before replace')
                os.replace(temp, path)
            finally:
                if temp.exists(): temp.unlink()
        else:
            write_text_atomic(path, json.dumps(after, ensure_ascii=False, indent=2) + '\n')
            if json.loads(path.read_text()) != after: raise ValueError('Tdoc artifact exact readback mismatch')
        entry['afterSha256'] = sha(path); durable_json(args.out, journal)
    journal['status'] = 'artifacts_applied'; durable_json(args.out, journal)
    journal['status'] = 'payloads_applying'; durable_json(args.out, journal)
    apply_payloads(client, journal, args.out)
    fence(inputs); journal['status'] = 'complete'; journal['bodyIdentityVectorOrUnknownFieldChanges'] = 0
    durable_json(args.out, journal)
    print(json.dumps(dict(status='complete', files=len(file_proposals), pointUpdates=sum(len(c['updates']) for c in journal['collections'].values())))); return 0


if __name__ == '__main__':
    raise SystemExit(main())
