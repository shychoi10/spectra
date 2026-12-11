#!/usr/bin/env python3
"""Validate all email structural SHACL shapes on each actual E-1 input thread.

A thread, its messages and senders form a closed RDF projection for every path
in email-ontology-shapes.ttl. The E/D ANCHORS property-graph contract is checked
separately by the loaders. Source bodies stay out of RDF and diagnostics;
validation opens no database, network connection or model.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/common'))
from common import axis
from common.atomic_io import write_json_atomic
from common.rdf_terms import normalize_string_literals
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/email/common/phase-1'))
from email_kg_rows import to_thread
from pyshacl import validate
from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef, XSD

EMAIL = Namespace('https://w3id.org/spectra/email#')
SH = Namespace('http://www.w3.org/ns/shacl#')
THREAD_FIELDS = ('threadKey', 'subject', 'totalMessages', 'earliestDate', 'latestDate',
                 'participantCount', 'overmergeSuspect')
MESSAGE_FIELDS = ('messageId', 'archiveCode', 'sentDate', 'roundNum', 'subject', 'messageIndex')


def project_thread(record, schema):
    """Use the loaders' pure row conversion; retain each exact property value."""
    row = to_thread(record)
    graph = Graph()

    def iri(kind, key):
        if not isinstance(key, str) or not key.strip():
            raise ValueError(f'{kind}: empty identity')
        return URIRef(str(EMAIL) + kind + '/' + quote(key, safe=''))

    def properties(node, values, names):
        for name in names:
            value = values.get(name)
            if value is None:
                continue
            datatype = schema.value(EMAIL[name], RDFS.range)
            if datatype in {XSD.string, XSD.dateTime} and not isinstance(value, str):
                raise ValueError(f'{name}: string required')
            if datatype == XSD.integer and type(value) is not int:
                raise ValueError(f'{name}: integer required')
            if datatype == XSD.boolean and type(value) is not bool:
                raise ValueError(f'{name}: boolean required')
            graph.add((node, EMAIL[name], Literal(value, datatype=datatype)))

    thread = iri('thread', row['threadKey'])
    graph.add((thread, RDF.type, EMAIL.EmailThread))
    properties(thread, row, THREAD_FIELDS)
    seen = set()
    delegates = set()
    for message in row['messages']:
        node = iri('message', message['id'])
        if node in seen:
            raise ValueError('duplicate message identity in thread')
        seen.add(node)
        delegate = iri('delegate', message['delegateId'])
        graph.add((node, RDF.type, EMAIL.EmailMessage))
        graph.add((delegate, RDF.type, EMAIL.Delegate))
        graph.add((thread, EMAIL.hasMessage, node))
        graph.add((node, EMAIL.inThread, thread))
        graph.add((node, EMAIL.sentBy, delegate))
        properties(node, message, MESSAGE_FIELDS)
        # E-1 uses ON CREATE for nameSurface: the first encountered spelling
        # is retained when the normalized sender identity repeats.
        if delegate not in delegates:
            properties(delegate, message, ('delegateId', 'nameSurface'))
            delegates.add(delegate)
    return normalize_string_literals(graph)


def validate_thread(record, schema, shapes):
    graph = project_thread(record, schema)
    targets = set(shapes.objects(None, SH.targetClass))
    focus = {subject for subject, _, cls in graph.triples((None, RDF.type, None)) if cls in targets}
    if not focus or not targets:
        raise ValueError('email SHACL has no target shapes or focus nodes')
    passed, report, _ = validate(graph, shacl_graph=shapes, inference='none', do_owl_imports=False)
    if not passed:
        # Keep error paths/messages; mail subjects and sender values stay local
        # in the actual input rather than appearing in diagnostic output.
        messages = sorted({str(value) for value in report.objects(None, SH.resultMessage)})
        raise ValueError('Email SHACL failure: ' + '; '.join(messages))
    return len(focus)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wg', choices=[f'RAN{i}' for i in range(1, 6)], required=True)
    args = parser.parse_args(argv)
    schema = Graph().parse(ROOT / 'ontology/schema/email-ontology.ttl')
    shapes = normalize_string_literals(Graph().parse(ROOT / 'ontology/schema/email-ontology-shapes.ttl'))
    path = axis.tree_path('corpus', wg=args.wg, track='email') / 'threads.jsonl'
    count = focus = 0
    with path.open(encoding='utf-8') as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                if record.get('wg') != args.wg:
                    raise ValueError('WG differs from selected partition')
                focus += validate_thread(record, schema, shapes)
            except (ValueError, TypeError, KeyError) as error:
                raise ValueError(f'threads.jsonl line {number}: {error}') from error
            count += 1
    if not count:
        raise ValueError('No email threads were validated')
    result = {'profile': 'complete-email-structural-shapes-per-thread', 'wg': args.wg,
              'passed': True, 'threads': count, 'focus_node_visits': focus,
              'target_classes': sorted(map(str, set(shapes.objects(None, SH.targetClass)))),
              'deferred_shape_constraints': 0, 'anchors_checked_by': 'E-1 loader and email CQ'}
    output = axis.tree_path('logs', wg=args.wg, track='email', phase=0) / 'shacl-structure.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(output, result)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f'Email SHACL build gate failed: {error}', file=sys.stderr)
        raise SystemExit(1)
