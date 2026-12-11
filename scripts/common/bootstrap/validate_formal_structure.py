#!/usr/bin/env python3
"""Check CR/TR source balance and loader relationships for one selected WG.

This gate reads the actual JSON/JSON-LD loader inputs. SHACL subsequently checks
RDF value constraints; the original RAN1 detailed validators also remain active.
It uses local metadata only and never starts a database or downloads documents.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import csv
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/common'))
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
from common import axis
from ontology.jsonld_context import canonical_document, canonical_reference, require_core_rdf_targets
from tr_impact_evidence import CAUSAL_TYPES, EVIDENCE_FIELDS, claim_of, evidence_instance

FORM_FIELDS = {'reason_for_change': 'reasonForChange',
               'summary_of_change': 'summaryOfChange',
               'consequences_if_not_approved': 'consequencesIfNotApproved'}
SPEC_FIELDS = {'affects_core_spec': 'affectsCoreSpec',
               'affects_test_spec': 'affectsTestSpec', 'affects_om_spec': 'affectsOMSpec'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def value(row, name, default=None):
    require(not (name in row and 'tdoc:' + name in row
                 and row[name] != row['tdoc:' + name]), f'Conflicting aliases: {name}')
    return row.get(name, row.get('tdoc:' + name, default))


def text(row, name):
    result = value(row, name)
    require(isinstance(result, str) and bool(result.strip()), f'Missing string {name}: {row}')
    return result


def ref_key(ref):
    if isinstance(ref, dict):
        require(set(ref) == {'@id'}, f'Invalid reference object: {ref}')
        ref = ref['@id']
    require(isinstance(ref, str) and bool(ref.strip()), f'Invalid reference: {ref}')
    ref = canonical_reference(ref)
    for prefix, replacement in (('tr:', 'tdoc:tr/'), ('impact:', 'tdoc:trimpact/'),
                                ('trimpact:', 'tdoc:trimpact/')):
        if ref.startswith(prefix):
            return replacement + ref[len(prefix):]
    return ref


def refs(row, name):
    result = value(row, name)
    if result is None:
        return set()
    entries = result if isinstance(result, list) else [result]
    normalized = [ref_key(item) for item in entries]
    require(len(set(normalized)) == len(normalized), f'Duplicate {name}: {row}')
    return set(normalized)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def source_rows(path, key=None, *, nonempty=True):
    rows = read_json(path)
    if key:
        require(isinstance(rows, dict), f'{path}: expected object with {key}')
        rows = rows.get(key)
    require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows),
            f'{path}: expected object list')
    require(not nonempty or bool(rows), f'{path}: empty selected source')
    return rows


def keyed(rows, identity):
    result = {}
    for row in rows:
        key = text(row, identity)
        require(key not in result, f'Duplicate {identity}: {key}')
        result[key] = row
    return result


def graph(path, classes=None, *, parse_rdf=True):
    document = read_json(path)
    require(isinstance(document, dict) and isinstance(document.get('@graph'), list),
            f'{path}: missing @graph')
    require(all(isinstance(row, dict) for row in document['@graph']), f'{path}: invalid node')
    if parse_rdf:
        require_core_rdf_targets(document)
    nodes = {}
    for row in document['@graph']:
        identity = ref_key(text(row, '@id'))
        types = row.get('@type')
        types = types if isinstance(types, list) else [types]
        normalized = {t.removeprefix('https://w3id.org/spectra#').removeprefix('tdoc:')
                      for t in types if isinstance(t, str)}
        require(bool(normalized) and (classes is None or bool(normalized & set(classes))),
                f'{path}: unexpected type {types}')
        require(identity not in nodes, f'{path}: duplicate identity {identity}')
        nodes[identity] = row
    return nodes


def instance_dir(root, wg, phase):
    return axis.tree_path('ontology_instances', wg=wg, phase=phase, root=root)


def validate_cr(root, wg):
    parsed = root / 'ontology/output/tsg/RAN/formal/parsed_cr' / wg
    document_path = parsed / 'cr_documents.json'
    sources = keyed(source_rows(document_path, 'cr_documents' if wg == 'RAN1' else 'documents'),
                    'tdoc_number')
    metadata = read_json(document_path).get('metadata', {})
    if 'unique_crs' in metadata:
        require(metadata['unique_crs'] == len(sources), 'CR source metadata count differs')
    for row in sources.values():
        for name in SPEC_FIELDS:
            values = row.get(name, [])
            require(isinstance(values, list) and all(isinstance(s, str) and s.strip() for s in values),
                    f'Invalid {name}: {row}')
        for name in (*FORM_FIELDS, 'cr_pack_id', 'spec_number', 'clauses_affected', 'release'):
            result = row.get(name)
            require(result is None or isinstance(result, str), f'Invalid {name}: {row}')
    if wg == 'RAN5':
        packs = keyed(source_rows(parsed / 'crpacks.json', 'packs'), 'crPackId')
        actual = set()
        for ident, row in packs.items():
            members = value(row, 'tdocNumbers')
            require(isinstance(members, list) and bool(members)
                    and all(isinstance(m, str) and m.strip() for m in members), f'Invalid pack {ident}')
            require(len(members) == len(set(members)), f'Duplicate members: {ident}')
            require(row.get('crCount', len(members)) == len(members), f'CRPack count differs: {ident}')
            for member in members:
                require(member in sources, f'Unknown CRPack member: {member}')
                actual.add((member, ident))
        expected = {(number, row['cr_pack_id']) for number, row in sources.items() if row.get('cr_pack_id')}
        require(actual == expected, 'CRPack membership differs from selected CR documents')
        return {'cr_documents': len(sources), 'crpacks': len(packs)}

    directory = instance_dir(root, wg, 4)
    packs = graph(directory / 'crpacks.jsonld', {'CRPack'})
    extensions = graph(directory / 'cr_extensions.jsonld', {'CR'})
    sections = graph(directory / 'section_extensions.jsonld', {'Section'})
    dynamic = graph(directory / 'spec_dynamic.jsonld', {'Spec'})
    source_ids = {'tdoc:' + number: row for number, row in sources.items()}
    require(set(extensions) <= set(source_ids), 'CR extensions contain unselected documents')
    for identity, row in source_ids.items():
        required = any(row.get(key) for key in (*FORM_FIELDS, *SPEC_FIELDS, 'cr_pack_id'))
        require(not required or identity in extensions, f'CR extension missing: {identity}')
        if identity not in extensions:
            continue
        output = extensions[identity]
        for source, target in FORM_FIELDS.items():
            require(value(output, target) == (row.get(source) or None), f'{identity}: {target} differs from source')
        expected_pack = {'tdoc:crpack/' + row['cr_pack_id']} if row.get('cr_pack_id') else set()
        require(refs(output, 'belongsToCRPack') == expected_pack, f'{identity}: CRPack source differs')
        for source, target in SPEC_FIELDS.items():
            expected = {'tdoc:spec/' + item.replace('.', '_') for item in row.get(source, [])}
            require(refs(output, target) == expected, f'{identity}: {target} differs from source')

    phase1 = instance_dir(root, wg, 1)
    # Upstream Phase-1/3 gates validate their RDF. These reads only build the
    # identity indexes needed for foreign keys; parsing a second RDF graph of
    # every TDoc/Section would multiply peak memory during a larger build.
    known_crs = set(graph(phase1 / 'tdocs.jsonld', parse_rdf=False))
    known_crs |= set(source_ids)
    pack_pairs = set()
    ownership = {}
    for ident, row in packs.items():
        require(ident == 'tdoc:crpack/' + text(row, 'crPackId'), 'CRPack identity differs')
        members = refs(row, 'hasCR')
        require(bool(members) and members <= known_crs, f'{ident}: unknown or empty CRPack members')
        for member in members:
            require(member not in ownership, f'CR belongs to multiple packs: {member}')
            ownership[member] = ident
            if member in extensions:
                pack_pairs.add((member, ident))
    inverse = {(ident, pack) for ident, row in extensions.items() for pack in refs(row, 'belongsToCRPack')}
    require(all(pack in packs for _, pack in inverse), 'CR references missing CRPack')
    require(pack_pairs == inverse, 'hasCR / belongsToCRPack differ')
    forward = {(ident, section) for ident, row in extensions.items() for section in refs(row, 'modifiesSection')}
    backward = {(cr, ident) for ident, row in sections.items() for cr in refs(row, 'modifiedByCR')}
    require(forward == backward, 'modifiesSection / modifiedByCR differ')
    require(set(sections) == {section for _, section in forward}, 'Section extensions include unrelated nodes')
    if forward:
        if wg == 'RAN4':
            known_sections = set()
            for path in (root / 'ontology/output/tsg/RAN/formal/parsed_ts' / wg).glob('ts_*_Rel-*.json'):
                document = read_json(path)
                known_sections.update('tdoc:section/' + text(row, 'sectionId') for row in document.get('sections', []))
        else:
            known_sections = set(graph(instance_dir(root, wg, 3) / 'release-aware/sections.jsonld', {'Section'}, parse_rdf=False))
        require({section for _, section in forward} <= known_sections, 'CR references unknown Phase-3 Section')
    known_specs = set(graph(phase1 / 'specs.jsonld', {'Spec'}, parse_rdf=False))
    for identity, row in dynamic.items():
        require(identity == 'tdoc:spec/' + text(row, 'specNumber').replace('.', '_'), 'Dynamic Spec identity differs')
    needed = {spec for row in extensions.values() for field in SPEC_FIELDS.values() for spec in refs(row, field)}
    require(set(dynamic) == needed - known_specs, 'Dynamic Spec coverage differs from CR targets')
    return {'cr_documents': len(sources), 'cr_extensions': len(extensions), 'crpacks': len(packs)}


def claim_signature(row):
    claim = claim_of(row)
    return tuple(claim[name] for name in ('trNumber', 'impactType', 'impactsSpec', 'impactsSection')) + (value(row, 'impactDescription') or '',)


def validate_tr(root, wg):
    parsed = root / 'ontology/output/tsg/RAN/formal/parsed_tr' / wg
    if wg == 'RAN1':
        source = source_rows(parsed / 'tr_metadata.json', 'technicalReports')
    else:
        source = source_rows(parsed / 'tr_documents.json', 'documents' if wg in {'RAN2', 'RAN3'} else None)
    selected = keyed(source, 'trNumber')
    directory = instance_dir(root, wg, 5)
    if wg == 'RAN5':
        reports = source
        impacts = source_rows(parsed / 'tr_impacts.json', nonempty=False)
        keyed(impacts, 'trImpactId')
    elif wg == 'RAN1':
        reports = list(graph(directory / 'technical_reports.jsonld', {'TechnicalReport'}).values())
        impacts = list(graph(directory / 'tr_impacts.jsonld', {'TRImpact'}).values())
    else:
        nodes = graph(directory / 'tr_ontology.jsonld', {'TechnicalReport', 'TRImpact'})
        reports = [row for row in nodes.values() if value(row, 'trNumber') is not None]
        impacts = [row for row in nodes.values() if value(row, 'trImpactId') is not None]
        require(len(reports) + len(impacts) == len(nodes), 'TR graph node lacks required identity')
    output = keyed(reports, 'trNumber')
    require(set(output) == set(selected), 'TR output differs from selected documents')
    for number, row in output.items():
        for field in ('trNumber', 'trVersion', 'trTitle', 'trStatus'):
            require(text(row, field) == text(selected[number], field), f'{number}: {field} differs from source')
        for field in ('scope', 'conclusions'):
            require((value(row, field) or None) == (selected[number].get(field) or None), f'{number}: {field} differs from source')

    csv_path = root / 'ontology/input/tsg/RAN/formal/TR' / wg / 'tr_impact_mapping.csv'
    with csv_path.open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream)
        require(set(('trNumber', 'impactType', 'impactsSpec', 'impactsSection', 'impactDescription')) <= set(reader.fieldnames or []),
                f'{csv_path}: missing CSV columns')
        csv_rows = list(reader)
    require(all(None not in row and all(v is not None for v in row.values()) for row in csv_rows), 'Malformed TR impact CSV row')
    if wg == 'RAN5':
        # Match the direct parser, which strips every CSV cell before storing it.
        csv_rows = [{key: val.strip() for key, val in row.items()} for row in csv_rows]
    expected = [row for row in csv_rows if row['trNumber'] in selected]
    for row in expected:
        require(row['impactType'] in CAUSAL_TYPES | {'NoChange', 'TopicalCandidate'}, 'Unknown TR impact type')
        require(row['impactType'] == 'NoChange' or bool(row['impactsSpec']), 'TR impact lacks target Spec')
    require(Counter(map(claim_signature, impacts)) == Counter(map(claim_signature, expected)),
            'TR impact claims differ from selected CSV rows')
    keyed(impacts, 'trImpactId')
    back = set()
    for row in impacts:
        claim = claim_of(row)
        require(claim['trNumber'] in selected, 'TR impact references unselected TR')
        if wg != 'RAN5':
            require(ref_key(text(row, '@id')) == 'tdoc:trimpact/' + text(row, 'trImpactId'), 'TR impact identity differs')
            require(refs(row, 'impactOfTR') == {'tdoc:tr/' + claim['trNumber']}, 'TR impact source reference differs')
            back.add(('tdoc:tr/' + claim['trNumber'], ref_key(row['@id'])))
        assessed = evidence_instance(root, wg, deepcopy(row))
        if wg != 'RAN5':
            assessed = canonical_document({'@graph': [assessed]}, wg=wg)['@graph'][0]
        for field in (*EVIDENCE_FIELDS, 'impactsSpec', 'candidateImpactsSpec', 'impactsSection', 'candidateImpactsSection', 'hasEvidence'):
            require(value(row, field) == value(assessed, field), f'TR impact {text(row, "trImpactId")}: {field} differs from source evidence')
    if wg != 'RAN5':
        forward = set()
        for number, row in output.items():
            require(ref_key(text(row, '@id')) == 'tdoc:tr/' + number, 'TechnicalReport identity differs')
            forward.update((ref_key(row['@id']), impact) for impact in refs(row, 'hasTRImpact'))
        require(forward == back, 'hasTRImpact / impactOfTR differ')
    return {'technical_reports': len(reports), 'tr_impacts': len(impacts)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wg', required=True, choices=[f'RAN{i}' for i in range(1, 6)])
    parser.add_argument('--phase', required=True, type=int, choices=[4, 5])
    args = parser.parse_args(argv)
    try:
        result = (validate_cr if args.phase == 4 else validate_tr)(ROOT, args.wg)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'FAIL {args.wg} Phase-{args.phase} structure: {exc}', file=sys.stderr)
        return 1
    print(json.dumps({'wg': args.wg, 'phase': args.phase, 'structure': result}, ensure_ascii=False))
    if args.wg == 'RAN1':
        original = ('cr-parser/04_validate_cr_jsonld.py' if args.phase == 4 else 'tr-parser/03_validate_jsonld.py')
        script = ROOT / 'scripts/tsg/RAN/formal/RAN1' / f'phase-{args.phase}' / original
        return subprocess.run([sys.executable, '-B', str(script)], cwd=ROOT, check=False).returncode
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
