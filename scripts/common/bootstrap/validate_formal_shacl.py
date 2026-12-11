#!/usr/bin/env python3
"""Run bounded SHACL value checks on one WG's actual build inputs.

The build profile retains local property constraints from the authoritative
shapes and schema. A separate connected Spec profile executes the authoritative
hub/release class, logical, nested-node and SPARQL rules on bounded metadata
bundles. Other cross-file rules are listed as deferred; the complete RDF audit remains separate.
No database, network, model or inference across unrelated documents is used.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
import sqlite3
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/common'))
from common import axis
from common.atomic_io import write_json_atomic
from ontology.jsonld_context import canonical_document, require_core_rdf_targets, schema_datatypes
from common.rdf_terms import normalize_string_literals
from rdflib import BNode, Graph, OWL, RDF, RDFS, Namespace, URIRef, XSD
from pyshacl import validate
from rdflib.util import from_n3

SH = Namespace('http://www.w3.org/ns/shacl#')
TDOC = Namespace('https://w3id.org/spectra#')
LOCAL = {SH.datatype, SH.nodeKind, SH.minCount, SH.maxCount, SH.minLength,
         SH.maxLength, SH.pattern, SH.flags, SH.minInclusive, SH.maxInclusive,
         SH.minExclusive, SH.maxExclusive, SH['in'], SH.hasValue, SH.message}
TARGETS = {SH.targetClass, SH.targetSubjectsOf, SH.targetObjectsOf, SH.targetNode}


def build_profile(schema: Graph, shapes: Graph, *, phase=None):
    """Select document-local constraints explicitly; report each deferred kind."""
    profile = Graph()
    deferred = Counter()

    def copy_list(head):
        for triple in shapes.triples((head, None, None)):
            profile.add(triple)
            if triple[1] == RDF.rest and triple[2] != RDF.nil:
                copy_list(triple[2])

    def local_rules(node, visited=None):
        visited = set() if visited is None else visited
        if node in visited:
            return
        visited.add(node)
        for pred, value in shapes.predicate_objects(node):
            if pred == SH.node and isinstance(value, URIRef):
                yield from local_rules(value, visited)
            else:
                yield pred, value

    for node in shapes.subjects(RDF.type, SH.NodeShape):
        targets = [(node, pred, value) for pred in TARGETS for value in shapes.objects(node, pred)]
        if not targets:
            continue
        profile.add((node, RDF.type, SH.NodeShape))
        for triple in targets:
            profile.add(triple)
        for pred, value in local_rules(node):
            if pred in TARGETS or pred in {RDF.type, RDFS.comment}:
                continue
            if pred == SH.property:
                paths = list(shapes.objects(value, SH.path))
                if len(paths) != 1 or not isinstance(paths[0], URIRef):
                    deferred['complex_path'] += 1
                    continue
                prop = BNode()
                profile.add((node, SH.property, prop))
                profile.add((prop, SH.path, paths[0]))
                for rule, operand in shapes.predicate_objects(value):
                    # Phase-4 adds modifiedByCR onto existing Phase-3 Sections.
                    # Their complete ownership is checked at p3.shacl; this
                    # delta document intentionally omits belongsToSpec.
                    if rule == SH.minCount and phase == 4 and (node, SH.targetClass, TDOC.Section) in shapes:
                        deferred['phase4_partial_section_minCount'] += 1
                        continue
                    if rule in LOCAL:
                        profile.add((prop, rule, operand))
                        if rule == SH['in']:
                            copy_list(operand)
                    elif rule != SH.path:
                        deferred[str(rule)] += 1
            elif pred in LOCAL:
                profile.add((node, pred, value))
                if pred == SH['in']:
                    copy_list(value)
            else:
                deferred[str(pred)] += 1

    # Enforce every declared literal/object property's representation even for
    # classes whose detailed shapes only cover a subset of available fields.
    for kind, rule, operand in ((OWL.ObjectProperty, SH.nodeKind, SH.IRI),
                                (OWL.DatatypeProperty, None, None)):
        for prop in schema.subjects(RDF.type, kind):
            node, constraint = BNode(), BNode()
            profile.add((node, RDF.type, SH.NodeShape))
            profile.add((node, SH.targetSubjectsOf, prop))
            profile.add((node, SH.property, constraint))
            profile.add((constraint, SH.path, prop))
            if rule:
                profile.add((constraint, rule, operand))
            else:
                ranges = list(schema.objects(prop, RDFS.range))
                if len(ranges) == 1:
                    profile.add((constraint, SH.datatype, ranges[0]))
    if not any(profile.subjects(RDF.type, SH.NodeShape)):
        raise ValueError('SHACL profile contains no node shapes')
    return normalize_string_literals(profile), dict(sorted(deferred.items()))


def validate_batch(document, schema, profile):
    graph = normalize_string_literals(require_core_rdf_targets(document))
    typed = list(graph.triples((None, RDF.type, None)))
    classes = set(schema.subjects(RDF.type, OWL.Class))
    focus = {subject for subject, _, cls in typed if cls in classes}
    if document['@graph'] and not focus:
        raise ValueError('Input has no typed core ontology focus nodes')
    # Only inherit explicitly typed classes, without inferring types from a
    # property's domain/range or importing the full corpus into memory.
    for subject, _, cls in typed:
        for parent in schema.transitive_objects(cls, RDFS.subClassOf):
            if isinstance(parent, URIRef):
                graph.add((subject, RDF.type, parent))
    ok, report, _ = validate(graph, shacl_graph=profile, inference='none',
                             do_owl_imports=False, advanced=False)
    if not ok:
        issues = []
        for result in report.subjects(RDF.type, SH.ValidationResult):
            issues.append({key: str(report.value(result, pred) or '') for key, pred in
                           [('focus', SH.focusNode), ('path', SH.resultPath),
                            ('message', SH.resultMessage)]})
        raise ValueError('SHACL local value constraint failure: ' + json.dumps(issues[:20], ensure_ascii=False))
    return len(focus)


def hub_profile(shapes):
    """Keep the authoritative Spec role/type/nested/SPARQL rules unchanged."""
    profile = Graph()
    visited = set()

    def copy(node):
        if node in visited:
            return
        visited.add(node)
        for triple in shapes.triples((node, None, None)):
            profile.add(triple)
            if isinstance(triple[2], BNode):
                copy(triple[2])

    for name in ('SpecHybridShape', 'InReleaseOfHubTargetShape'):
        node = TDOC[name]
        if (node, RDF.type, SH.NodeShape) not in shapes:
            raise ValueError('Missing authoritative hub shape: ' + name)
        copy(node)
    return normalize_string_literals(profile)


def validate_hub_contract(documents_iter, shapes, *, require_variant=True):
    """Check each variant and its actual reference nodes with disk-backed metadata.

    Only generated JSON-LD metadata is indexed. Each SHACL graph contains at most
    one focus Spec and its direct hub/release targets; no source document or database is
    opened. SQLite also checks release-key uniqueness across these small graphs.
    The temporary index is removed on success and failure.
    """
    profile = hub_profile(shapes)
    properties = {RDF.type, TDOC.specNumber, TDOC.specRelease, TDOC.inReleaseOf,
                  TDOC.specInRelease, TDOC.releaseName}
    with tempfile.TemporaryDirectory(prefix='spectra-shacl-hubs-') as temporary:
        connection = sqlite3.connect(str(Path(temporary) / 'metadata.sqlite'))
        try:
            connection.execute('CREATE TABLE facts (s TEXT, p TEXT, o TEXT, PRIMARY KEY(s,p,o))')
            for document in documents_iter:
                rows = document.get('@graph')
                if not isinstance(rows, list):
                    raise ValueError('Hub input requires @graph list')
                # Parse bounded batches, retaining only the identity properties.
                for start in range(0, len(rows), 250):
                    graph = normalize_string_literals(require_core_rdf_targets(
                        {**document, '@graph': rows[start:start + 250]}))
                    connection.executemany('INSERT OR IGNORE INTO facts VALUES (?,?,?)',
                        ((str(s), str(p), o.n3()) for s, p, o in graph if p in properties))
            connection.commit()
            connection.execute('CREATE INDEX by_predicate ON facts(p,o,s)')
            untyped_variant = connection.execute(
                'SELECT DISTINCT role.s FROM facts role WHERE role.p IN (?,?,?) '
                'AND NOT EXISTS (SELECT 1 FROM facts t WHERE t.s=role.s AND t.p=? AND t.o=?) LIMIT 1',
                (str(TDOC.specRelease), str(TDOC.inReleaseOf), str(TDOC.specInRelease),
                 str(RDF.type), TDOC.Spec.n3())).fetchone()
            if untyped_variant:
                raise ValueError('SHACL hub contract: variant metadata requires explicit Spec type: ' + untyped_variant[0])
            duplicate = connection.execute(
                'SELECT n.o,r.o,COUNT(DISTINCT n.s) FROM facts n JOIN facts r ON n.s=r.s '
                'JOIN facts t ON n.s=t.s WHERE n.p=? AND r.p=? AND t.p=? AND t.o=? '
                'GROUP BY n.o,r.o HAVING COUNT(DISTINCT n.s)>1 LIMIT 1',
                (str(TDOC.specNumber), str(TDOC.specRelease), str(RDF.type), TDOC.Spec.n3())).fetchone()
            if duplicate:
                raise ValueError('SHACL hub contract: duplicate (specNumber, specRelease) identity')
            count = variants = 0
            subjects = connection.execute('SELECT s FROM facts WHERE p=? AND o=? ORDER BY s',
                                          (str(RDF.type), TDOC.Spec.n3()))
            for (subject,) in subjects:
                own = list(connection.execute('SELECT p,o FROM facts WHERE s=?', (subject,)))
                is_variant = any(p == str(TDOC.specRelease) for p, _ in own)
                targets = {str(from_n3(o)) for p, o in own
                           if p in {str(TDOC.inReleaseOf), str(TDOC.specInRelease)}}
                if len(targets) > 4:
                    raise ValueError('SHACL hub contract: excess hub/release targets')
                graph = Graph()
                for node in {subject, *targets}:
                    for pred, operand in connection.execute('SELECT p,o FROM facts WHERE s=?', (node,)):
                        graph.add((URIRef(node), URIRef(pred), from_n3(operand)))
                ok, report, _ = validate(graph, shacl_graph=profile, inference='none',
                                         do_owl_imports=False, advanced=False)
                if not ok:
                    messages = [str(value) for value in report.objects(None, SH.resultMessage)]
                    raise ValueError('SHACL hub contract failure at ' + subject + ': ' + '; '.join(messages[:8]))
                count += 1
                variants += int(is_variant)
            if not count or (require_variant and not variants):
                raise ValueError('SHACL hub contract: no Spec variants validated' if require_variant else
                                 'SHACL hub contract: no Spec nodes validated')
            return {'profile': 'connected-spec-hubs', 'spec_nodes': count, 'variants': variants,
                    'authoritative_shapes': ['SpecHybridShape', 'InReleaseOfHubTargetShape'],
                    'checks': ['xone', 'class', 'nested-node', 'hub-number', 'release-name', 'unique-release-key'],
                    'full_corpus_shacl_conformance': False}
        finally:
            connection.close()


def hub_documents(root, wg):
    """Read Phase-1 reference artifacts and the actual Phase-3 generated input."""
    directory = axis.tree_path('ontology_instances', wg=wg, phase=1, root=root)
    for name in ('specs.jsonld', 'releases.jsonld'):
        path = directory / name
        if not path.is_file():
            raise ValueError('Hub contract requires Phase-1 reference JSON-LD: ' + str(path))
        yield json.loads(path.read_text())
    # Phase-11의 실제 재파싱 판본에서 생성한 추가 참조다. 최초 Phase-1
    # 파일·개수 계약은 보존하며, 묶음의 baseline·원문 투영·게시 SHA를 먼저 검사한다.
    common_formal = Path(__file__).resolve().parents[2] / 'tsg/RAN/formal/common'
    if str(common_formal) not in sys.path:
        sys.path.insert(0, str(common_formal))
    from ts_update_references import reference_documents
    yield from reference_documents(root, wg)
    for _, document in documents(root, wg, 3):
        yield document


def direct_document(rows):
    """Check native scalar types before JSON-LD datatype bindings can coerce them."""
    datatypes = schema_datatypes()
    for row in rows:
        for key, value in row.items():
            datatype = datatypes.get(key.removeprefix('tdoc:'))
            if value is None or datatype is None:
                continue
            values = value if isinstance(value, list) else [value]
            for item in values:
                if datatype in {XSD.string, XSD.anyURI, XSD.dateTime} and not isinstance(item, str):
                    raise ValueError(f'{key}: native string required')
                if datatype == XSD.boolean and type(item) is not bool:
                    raise ValueError(f'{key}: native boolean required')
                if datatype == XSD.integer and type(item) is not int:
                    raise ValueError(f'{key}: native integer required')
    return canonical_document({'@graph': rows})


def project_ts_document(data, *, incoming_references=None):
    """Represent the direct loader's values and source-derived reciprocal edges.

    Incoming cross-file references are supplied by the disk-backed build-input
    index. A standalone document uses only references present in that document.
    Only actual parsed Sections receive nodes; an unresolved reference does not
    synthesize a target or its type. Hierarchy and containment reverse edges are
    derived from the parent/owner IDs consumed by the direct loader.
    """
    referenced_by = defaultdict(list)
    children = defaultdict(list)
    contains = {'table': defaultdict(list), 'figure': defaultdict(list)}
    for section in data['sections']:
        if incoming_references is None:
            for target in section.get('references', []):
                referenced_by[target].append(section['sectionId'])
        if section.get('parentSectionId'):
            children[section['parentSectionId']].append(section['sectionId'])
    for collection, stem in (('tables', 'table'), ('figures', 'figure')):
        for value in data[collection]:
            if value.get('sectionId'):
                contains[stem][value['sectionId']].append(value[stem + 'Id'])
    number, release = data['spec_number'], data['release']
    spec = 'tdoc:spec/' + number.replace('.', '_') + '-' + release
    hub = 'tdoc:spec/' + number.replace('.', '_')
    rel = 'tdoc:release/' + release.replace('-', '_')
    rows = [{'@id': spec, '@type': 'tdoc:Spec', 'specNumber': number,
             'specRelease': release, 'specVersion': data.get('specVersion', 'unknown'),
             'inReleaseOf': hub, 'specInRelease': rel}]
    roots = ['tdoc:section/' + section['sectionId'] for section in data['sections']
             if section.get('parentSectionId') is None]
    if roots:
        rows[0]['hasSection'] = roots
    for section in data['sections']:
        row = {'@id': 'tdoc:section/' + section['sectionId'], '@type': 'tdoc:Section',
               **{key: section[key] for key in ('sectionId', 'sectionNumber', 'sectionTitle', 'level')},
               'isVoid': section.get('isVoid', False), 'belongsToSpec': spec, 'specNumber': number}
        if section.get('parentSectionId'):
            row['parentSection'] = 'tdoc:section/' + section['parentSectionId']
        sid = section['sectionId']
        if children[sid]:
            row['hasSubSection'] = ['tdoc:section/' + value for value in children[sid]]
        if section.get('references'):
            row['referencesSection'] = ['tdoc:section/' + value for value in section['references']]
        incoming = incoming_references(sid) if incoming_references else referenced_by[sid]
        if incoming:
            row['referencedBySection'] = ['tdoc:section/' + value for value in incoming]
        for stem in ('table', 'figure'):
            if contains[stem][sid]:
                row['contains' + stem.title()] = [f'tdoc:{stem}/' + value
                                                 for value in contains[stem][sid]]
        rows.append(row)
    for collection, cls, stem in (('tables', 'TSTable', 'table'), ('figures', 'TSFigure', 'figure')):
        for value in data[collection]:
            row = {'@id': f'tdoc:{stem}/' + value[stem + 'Id'], '@type': f'tdoc:{cls}',
                   stem + 'Id': value[stem + 'Id'], stem + 'Number': value[stem + 'Number'],
                   stem + 'Caption': value.get(stem + 'Caption')}
            if value.get('sectionId'):
                row[stem + 'InSection'] = 'tdoc:section/' + value['sectionId']
            rows.append(row)
    return direct_document(rows)


def direct_ts_documents(paths):
    """Project one parsed TS at a time, including incoming cross-file references.

    Keep source/target identities in temporary SQLite rather than retaining all
    parsed files or a corpus-sized RDF graph. Two sequential input passes keep
    that memory bound. The index is removed on completion, malformed input, or
    explicit closure of the iterator by its caller.
    """
    with tempfile.TemporaryDirectory(prefix='spectra-shacl-ts-refs-') as temporary:
        connection = sqlite3.connect(str(Path(temporary) / 'references.sqlite'))
        try:
            connection.execute('CREATE TABLE refs (source TEXT, target TEXT, PRIMARY KEY(source,target))')
            for path in paths:
                data = json.loads(path.read_text())
                connection.executemany('INSERT OR IGNORE INTO refs VALUES (?,?)',
                    ((section['sectionId'], target) for section in data['sections']
                     for target in section.get('references', [])))
            connection.execute('CREATE INDEX by_target ON refs(target,source)')
            connection.commit()

            def incoming(sid):
                return [source for (source,) in connection.execute(
                    'SELECT source FROM refs WHERE target=? ORDER BY source', (sid,))]

            for path in paths:
                yield path, project_ts_document(json.loads(path.read_text()), incoming_references=incoming)
        finally:
            connection.close()


def documents(root, wg, phase):
    """Yield actual JSON-LD or a validation-only projection of direct JSON input."""
    directory = axis.tree_path('ontology_instances', wg=wg, phase=phase, root=root)
    files = sorted(directory.rglob('*.jsonld'))
    # RAN4/5 load TS directly; their release_integrity gate validates the full
    # parsed contract. Preserve loader property values in the RDF projection.
    if phase == 3 and wg in {'RAN4', 'RAN5'}:
        directory = root / 'ontology/output/tsg/RAN/formal/parsed_ts' / wg
        yield from direct_ts_documents(sorted(directory.glob('ts_*_Rel-*.json')))
        return
    if phase == 4 and wg == 'RAN5':
        directory = root / 'ontology/output/tsg/RAN/formal/parsed_cr' / wg
        for name, key, cls, identity, source_identity in (
                ('crpacks.json', 'packs', 'CRPack', 'crPackId', 'crPackId'),
                ('cr_documents.json', 'documents', 'CR', 'tdocNumber', 'tdoc_number')):
            path = directory / name
            data = json.loads(path.read_text())
            rows = data.get(key)
            if not isinstance(rows, list) or not rows:
                raise ValueError(f'{path}: {key} must be a nonempty list')
            projected = []
            for row in rows:
                ident = row.get(source_identity)
                if not isinstance(ident, str) or not ident.strip():
                    raise ValueError(f'{path}: missing {source_identity}')
                values = {'@id': f'tdoc:{cls}/{ident}', '@type': f'tdoc:{cls}', identity: ident}
                mapping = ({'tsgMeeting': 'tsgMeeting'} if cls == 'CRPack' else
                           {'reason_for_change': 'reasonForChange', 'summary_of_change': 'summaryOfChange',
                            'consequences_if_not_approved': 'consequencesIfNotApproved'})
                for source, target in mapping.items():
                    if source in row:
                        values[target] = row[source]
                projected.append(values)
            yield path, direct_document(projected)
        return
    if phase == 5 and wg == 'RAN5':
        directory = root / 'ontology/output/tsg/RAN/formal/parsed_tr' / wg
        for name, cls, identity in (('tr_documents.json', 'TechnicalReport', 'trNumber'),
                                    ('tr_impacts.json', 'TRImpact', 'trImpactId')):
            path = directory / name
            rows = json.loads(path.read_text())
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise ValueError(f'{path}: expected object list')
            if name == 'tr_documents.json' and not rows:
                raise ValueError(f'{path}: no TR documents')
            projected = []
            for row in rows:
                required = (identity, 'trVersion', 'trTitle', 'trStatus') if cls == 'TechnicalReport' else (identity, 'impactType')
                if any(not isinstance(row.get(key), str) or not row[key].strip() for key in required):
                    raise ValueError(f'{path}: missing required field in {required}')
                # Preserve registered RDF properties; parser-only locators stay
                # in the original JSON and are checked by the loader contract.
                values = {key: value for key, value in row.items() if not key.startswith('_')}
                projected.append({**values, '@id': f'tdoc:{cls}/{row[identity]}', '@type': f'tdoc:{cls}'})
            yield path, direct_document(projected)
        # Qualified evidence JSON-LD is also produced by this parser.
    for path in files:
        yield path, json.loads(path.read_text())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wg', choices=[f'RAN{i}' for i in range(1, 6)], required=True)
    parser.add_argument('--phase', type=int, choices=(1, 3, 4, 5), required=True)
    parser.add_argument('--batch-size', type=int, default=250)
    args = parser.parse_args(argv)
    if not 1 <= args.batch_size <= 1000:
        parser.error('--batch-size must be between 1 and 1000')
    schema = Graph().parse(ROOT / 'ontology/schema/tdoc-ontology.ttl')
    shapes = Graph().parse(ROOT / 'ontology/schema/tdoc-ontology-shapes.ttl')
    profile, deferred = build_profile(schema, shapes, phase=args.phase)
    count, focus = 0, 0
    inputs = []
    for path, document in documents(ROOT, args.wg, args.phase):
        if not isinstance(document, dict) or not isinstance(document.get('@graph'), list):
            raise ValueError(f'{path}: @graph list required')
        rows = document['@graph']
        for start in range(0, len(rows), args.batch_size):
            focus += validate_batch({**document, '@graph': rows[start:start + args.batch_size]}, schema, profile)
        inputs.append({'path': str(path.relative_to(ROOT)), 'nodes': len(rows)})
        count += 1
    if not count or not focus:
        raise ValueError('No nonempty typed input was validated')
    hub_result = (validate_hub_contract(hub_documents(ROOT, args.wg), shapes)
                  if args.phase == 3 else None)
    result = {'connected_spec_hubs': hub_result, 'profile': 'document-local-values', 'wg': args.wg, 'phase': args.phase,
              'files': inputs, 'focus_node_visits': focus, 'passed': True,
              'profile_shape_nodes': len(set(profile.subjects(RDF.type, SH.NodeShape))),
              'deferred_constraints': deferred,
              'deferred_scope': 'local-value profile; connected_spec_hubs separately executes the two named Spec shapes',
              'full_shacl_conformance': False,
              'full_audit': ('python3 -B scripts/common/validation/ontology_verification/validate_ontology.py '
                             '--check shacl --data <connected-rdf-input>')}
    output = axis.tree_path('logs', wg=args.wg, phase=args.phase) / 'shacl-local-values.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(output, result)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f'SHACL build gate failed: {error}', file=sys.stderr)
        raise SystemExit(1)
