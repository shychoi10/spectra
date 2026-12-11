#!/usr/bin/env python3
"""Reconcile source-checked leading liaison IDs in canonical JSON-LD and Neo4j.

Spec: Phase-1 source-first replyTo/replyIn contract.
Ontology: a leading Tdoc number and its LS title denote one existing Tdoc.
Cycle: exact source-cell and actual-document evidence -> guarded endpoint repair.
Usage: python3 -B scripts/common/ontology/reconcile_liaison_references.py [--apply]
LLM/API calls: none. Default service access is read-only.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sys

from neo4j import GraphDatabase, READ_ACCESS

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/common'))
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
from common import axis, credentials, review_artifacts  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
from ontology.jsonld_context import reference_identifier  # noqa: E402
from tdoc_reference_fields import described_liaison_target  # noqa: E402


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_evidence(root, review):
    import openpyxl
    import decision_disposition as d
    cell = review['sourceCell']
    path = root / cell['path']
    source_bytes = path.read_bytes()
    if hashlib.sha256(source_bytes).hexdigest() != cell['sha256']:
        raise ValueError('Liaison reference master source changed')
    book = openpyxl.load_workbook(io.BytesIO(source_bytes), read_only=True, data_only=True)
    try:
        sheet = book[cell['sheet']]
        headers = next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))
        values = next(sheet.iter_rows(min_row=cell['row'], max_row=cell['row'], values_only=True))
        actual = dict(zip(headers, values))
        if (str(actual.get(cell['field'])) != cell['value']
                or str(actual.get(cell['tdocField'])) != cell['tdocValue']
                or review['id'] != 'tdoc:' + cell['tdocValue']
                or described_liaison_target(cell['value']) != review['target']):
            raise ValueError('Liaison reference exact master row or identity differs')
    finally:
        book.close()
    roles = set()
    for evidence in review['actualDocuments']:
        texts, sha, _ = d.source_blocks(str((root / evidence['path']).resolve()))
        locator = re.fullmatch(r'word/document.xml accepted body blocks \[(\d+),(\d+)\)', evidence['locator'])
        if (locator is None or not 0 <= int(locator[1]) < int(locator[2]) <= len(texts)
                or not isinstance(evidence['quote'], str) or not evidence['quote'].strip()
                or sha != evidence['sha256'] or digest(root / evidence['path']) != sha
                or '\n'.join(texts[int(locator[1]):int(locator[2])]) != evidence['quote']):
            raise ValueError('Liaison reference actual document evidence changed')
        own = cell['tdocValue'] if evidence['role'] == 'reply' else review['target']
        if own not in texts[0]:
            raise ValueError('Liaison reference actual own-document cover is unbound')
        roles.add(evidence['role'])
    if roles != {'reply', 'incoming'}:
        raise ValueError('Both outgoing and incoming original documents are required')


def project(document, reviews):
    after = deepcopy(document)
    nodes = {n['@id']: n for n in after['@graph']}
    if len(nodes) != len(after['@graph']):
        raise ValueError('Canonical Tdoc identities are duplicated')
    rows = []
    for review in reviews:
        node, target = nodes[review['id']], 'tdoc:' + review['target']
        if target not in nodes:
            raise ValueError('The actual incoming Tdoc has no canonical endpoint')
        prop = review['property']
        if prop != 'replyTo':
            raise ValueError('Only source-checked replyTo fields are supported')
        before = node[prop]
        values = before if isinstance(before, list) else [before]
        found = 0
        corrected = []
        for value in values:
            raw = reference_identifier(value)
            primary = described_liaison_target(value)
            if primary is not None:
                if primary != review['target'] or raw != review['sourceCell']['value']:
                    raise ValueError('Canonical reference differs from its exact source cell')
                value = target
                found += 1
            elif value == target:
                found += 1
            corrected.append(value)
        if found != 1:
            raise ValueError('Expected one exact source reference in the target property')
        node[prop] = corrected if isinstance(before, list) else corrected[0]
        rows.append(dict(id=review['id'], target=target, before=before, after=node[prop],
                         liveBefore=map_live(before), liveAfter=map_live(node[prop])))
    return after, rows


def map_live(value):
    return ['tdoc:' + reference_identifier(v) for v in value] if isinstance(value, list) else 'tdoc:' + reference_identifier(value)


def state(session, ids):
    nodes = [dict(r) for r in session.run(
        'MATCH (n:Tdoc) WHERE n.id IN $ids RETURN n.id AS id, labels(n) AS labels, properties(n) AS properties ORDER BY id', ids=ids)]
    edges = [dict(r) for r in session.run(
        'MATCH (a)-[r]->(b) WHERE a.id IN $ids OR b.id IN $ids RETURN elementId(r) AS eid, a.id AS source, b.id AS target, type(r) AS relation, properties(r) AS properties ORDER BY eid', ids=ids)]
    return dict(nodes=nodes, edges=edges)


def verify_after(before, after, rows):
    expected = deepcopy(before['nodes'])
    for row in rows:
        own = next(n for n in expected if n['id'] == row['id'])
        own['properties']['_replyTo'] = row['liveAfter']
    if after['nodes'] != expected:
        raise ValueError('Unrelated document properties changed during reference repair')
    old_edges = {e['eid']: e for e in before['edges']}
    new_edges = {e['eid']: e for e in after['edges']}
    if any(new_edges.get(eid) != edge for eid, edge in old_edges.items()):
        raise ValueError('An original incident edge changed during reference repair')
    allowed = set()
    for row in rows:
        allowed.add((row['id'], row['target'], 'REPLY_TO'))
        target = next(n for n in before['nodes'] if n['id'] == row['target'])
        own = target['properties'].get('_replyIn')
        if own is None or row['id'] in (own if isinstance(own, list) else [own]):
            allowed.add((row['target'], row['id'], 'REPLY_IN'))
    actual = {(e['source'], e['target'], e['relation']) for e in after['edges']}
    if not allowed <= actual or any(
            (e['source'], e['target'], e['relation']) not in allowed or e['properties']
            for eid, e in new_edges.items() if eid not in old_edges):
        raise ValueError('Reference repair did not add exactly its permitted semantic edges')


def run(wg, reviews, output, apply):
    path = axis.tree_path('ontology_instances', wg=wg, phase=1, root=ROOT) / 'tdocs.jsonld'
    for review in reviews:
        validate_evidence(ROOT, review)
    old_bytes = path.read_bytes()
    source_sha = hashlib.sha256(old_bytes).hexdigest()
    output = output.with_name(output.stem + '_' + source_sha[:16]
                              + ('_apply' if apply else '_plan') + output.suffix)
    document, rows = project(json.loads(old_bytes), reviews)
    ids = sorted({r[key] for r in rows for key in ('id', 'target')})
    driver = GraphDatabase.driver(axis.bolt_uri(wg), auth=credentials.neo4j_auth())
    try:
        with driver.session(default_access_mode=READ_ACCESS) as session:
            before = state(session, ids)
        if {n['id'] for n in before['nodes']} != set(ids):
            raise ValueError('Source or target live endpoint is missing')
        for row in rows:
            own = next(n for n in before['nodes'] if n['id'] == row['id'])
            if own['properties'].get('_replyTo') not in (row['liveBefore'], row['liveAfter']):
                raise ValueError('Live source reference changed or differs from canonical source')
        report = dict(wg=wg, receiptPath=str(output.relative_to(ROOT)), sourcePath=str(path.relative_to(ROOT)), sourceSha256=source_sha,
                      rows=rows, before=before, applied=False)
        write_text_atomic(output, json.dumps(report, ensure_ascii=False, indent=2))
        if not apply:
            return report
        backup = output.with_suffix('.preimage.jsonld.gz')
        with gzip.open(backup, 'wb') as handle:
            handle.write(old_bytes)
        report['sourcePreimage'] = str(backup.relative_to(ROOT))
        with driver.session() as session, session.begin_transaction() as tx:
            if state(tx, ids) != before or digest(path) != source_sha:
                raise ValueError('Canonical source or live incident state changed after preflight')
            for review in reviews:
                validate_evidence(ROOT, review)
            for row in rows:
                result = tx.run('MATCH (a:Tdoc {id:$id}),(b:Tdoc {id:$target}) SET a._replyTo=$value MERGE (a)-[:REPLY_TO]->(b) RETURN count(a) AS n',
                                id=row['id'], target=row['target'], value=row['liveAfter']).single()
                if result['n'] != 1:
                    raise ValueError('Reference repair did not reach one exact endpoint pair')
                tx.run('MATCH (a:Tdoc {id:$id}),(b:Tdoc {id:$target}) WHERE b._replyIn IS NULL OR $id IN CASE WHEN b._replyIn IS :: LIST<ANY> THEN b._replyIn ELSE [b._replyIn] END MERGE (b)-[:REPLY_IN]->(a)', id=row['id'], target=row['target']).consume()
            after = state(tx, ids)
            verify_after(before, after, rows)
            if digest(path) != source_sha:
                raise ValueError('Canonical source changed before commit')
            write_text_atomic(path, json.dumps(document, ensure_ascii=False, indent=2))
            try:
                tx.commit()
            except Exception:
                write_text_atomic(path, old_bytes.decode())
                raise
        with driver.session(default_access_mode=READ_ACCESS) as session:
            verify_after(before, state(session, ids), rows)
        if json.loads(path.read_text()) != document:
            raise ValueError('Canonical reference final readback differs')
        report.update(applied=True, after=after, finalSourceSha256=digest(path))
        write_text_atomic(output, json.dumps(report, ensure_ascii=False, indent=2))
        return report
    finally:
        driver.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--wg', action='append', choices=['RAN2', 'RAN3', 'RAN5'])
    parser.add_argument('--evidence', type=Path, default=review_artifacts.current_review_input(ROOT, 'liaison_reference_source_evidence.json'))
    args = parser.parse_args()
    reviews = json.loads(args.evidence.read_text())['rows']
    for wg in args.wg or ['RAN2', 'RAN3', 'RAN5']:
        selected = [r for r in reviews if r['wg'] == wg]
        if not selected:
            raise ValueError('No source-checked review for ' + wg)
        output = review_artifacts.review_root(ROOT, wg) / 'liaison_reference_reconciliation.json'
        result = run(wg, selected, output, args.apply)
        print(json.dumps(dict(wg=wg, repairs=len(result['rows']), applied=result['applied'],
                              finalSourceSha256=result.get('finalSourceSha256'))))


if __name__ == '__main__':
    main()
