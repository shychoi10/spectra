#!/usr/bin/env python3
"""audit_formal_jsonld.py — measure current formal JSON-LD as standard RDF.

Spec: docs/common/process/internal_ontology_guide.md
Ontology: ontology/schema/{tdoc-ontology,tdoc-ontology-shapes}.ttl
Cycle: all current formal instances → RDF contract and integration audit
배경: exported instances require declared RDF terms and structural closure.
사용: python3 -B scripts/common/ontology/audit_formal_jsonld.py [--validate-structure]
LLM 호출: 없음. Local RDF validation results are recorded in audit receipts.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import gc
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory

from rdflib import Graph, Literal, Namespace, OWL, RDF, URIRef, XSD

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT/'scripts/common'))
from ontology.jsonld_context import (  # noqa: E402
    SPECTRA_NAMESPACE, require_core_rdf_targets, schema_datatypes, schema_object_properties,
)
from common.atomic_io import publish_text_set, write_text_atomic  # noqa: E402
from common import axis, review_artifacts  # noqa: E402
BASE = axis.tree_path('ontology_instances', tsg='RAN', root=ROOT)
OUT = review_artifacts.review_root(ROOT)
TDOC = Namespace(SPECTRA_NAMESPACE)
STRUCTURAL = {TDOC[n] for n in ('specNumber','specRelease','specVersion','inReleaseOf','specInRelease',
               'releaseName','belongsToSpec','hasSection','parentSection','sectionNumber')}
FOCUS = {TDOC[n] for n in ('Spec','Section','Release')}
BAD_IRI = re.compile(r'[<>"{}|^`\\\x00-\x20]')


def property_contract_error(predicate, obj, object_properties, datatypes, declared_properties):
    """Check expanded RDF predicates, including fields absent from the schema."""
    if predicate == RDF.type:
        return None
    if predicate not in declared_properties:
        return 'undeclared_property'
    if predicate in object_properties and not isinstance(obj, URIRef):
        return 'object_property_non_iri'
    if predicate in datatypes:
        if not isinstance(obj, Literal) or obj.datatype != datatypes[predicate]:
            return 'datatype_mismatch'
        if obj.ill_typed:
            return 'invalid_lexical_form'
    return None


class FunctionalPropertyAudit:
    """Check canonical values across artifacts, within each actual WG partition.

    OWL functional properties can equate distinct resource values. A publication
    export instead requires one canonical value, with every source named when
    artifacts disagree. This checks explicit triples; SHACL checks structure.
    """
    def __init__(self, schema):
        self.properties = set(schema.subjects(RDF.type, OWL.FunctionalProperty))
        self.db = sqlite3.connect(':memory:')
        try:
            self.db.execute('''CREATE TABLE assertions (
                wg TEXT, subject TEXT, predicate TEXT, value TEXT, source TEXT,
                PRIMARY KEY(wg,subject,predicate,value,source)) WITHOUT ROWID''')
        except BaseException:
            self.db.close()
            raise

    def add_graph(self, wg, source, graph):
        def rows():
            for predicate in self.properties:
                for subject, obj in graph.subject_objects(predicate):
                    # RDF 1.1 simple and xsd:string literals denote the same term.
                    if isinstance(obj, Literal) and obj.datatype == XSD.string:
                        obj = Literal(str(obj))
                    yield wg, str(subject), str(predicate), obj.n3(), source
        self.db.executemany('INSERT OR IGNORE INTO assertions VALUES (?,?,?,?,?)', rows())

    def report(self):
        conflicts = []
        for wg, subject, predicate, count in self.db.execute('''
            SELECT wg,subject,predicate,count(DISTINCT value) FROM assertions
            GROUP BY wg,subject,predicate HAVING count(DISTINCT value)>1
            ORDER BY wg,subject,predicate'''):
            sources = {}
            for value, source in self.db.execute('''SELECT value,source FROM assertions
                WHERE wg=? AND subject=? AND predicate=? ORDER BY value,source''',
                (wg, subject, predicate)):
                sources.setdefault(value, []).append(source)
            conflicts.append({'wg':wg, 'subject':subject, 'predicate':predicate,
                              'distinctValues':count, 'values':sources})
        counts = {}
        for wg, bindings, values, sources in self.db.execute('''
            SELECT wg,count(DISTINCT subject||char(0)||predicate),
                count(DISTINCT subject||char(0)||predicate||char(0)||value),count(*)
            FROM assertions GROUP BY wg ORDER BY wg'''):
            counts[wg] = {'functionalBindings':bindings, 'distinctValueTriples':values,
                          'sourceAssertions':sources}
        return {'scope':'Explicit canonical functional-property values in the complete '
                         'per-WG artifact union and direct-loader structural sources.',
                'properties':sorted(map(str,self.properties)), 'workgroups':counts,
                'conflictCount':len(conflicts), 'conflicts':conflicts,
                'passed':not conflicts}

    def close(self):
        self.db.close()


def add_parsed_structural_closure(integrated, functional=None):
    """RAN4/5 loaders consume parsed TS directly; their JSON-LD is a supplement.

    Include those declared base inputs rather than treating partial extension
    nodes as complete Section descriptions. All facts come from actual parsed
    records, using the same release-keyed identities as the TS loaders.
    """
    sources = {}
    for wg in ('RAN4', 'RAN5'):
        graph = integrated.setdefault(wg, Graph())
        parsed_dir = axis.tree_path('ontology_output', wg=wg, doc_type='parsed_ts', root=ROOT)
        paths = sorted(parsed_dir.glob('ts_*_Rel-*.json'))
        if not paths:
            raise ValueError(f'{wg}: direct-loader structural base is absent')
        for path in paths:
            raw = path.read_bytes()
            sources[str(path.relative_to(ROOT))] = hashlib.sha256(raw).hexdigest()
            ts = json.loads(raw)
            source_graph = Graph()
            def add(triple):
                graph.add(triple)
                source_graph.add(triple)
            spec_number, release = ts['spec_number'], ts['release']
            hub = TDOC[f"spec/{spec_number.replace('.', '_')}"]
            spec = URIRef(f'{hub}/{release}')
            rel = TDOC[f"release/{release.replace('-', '_')}"]
            for triple in ((hub, RDF.type, TDOC.Spec),
                           (hub, TDOC.specNumber, Literal(spec_number, datatype=XSD.string)),
                           (spec, RDF.type, TDOC.Spec),
                           (spec, TDOC.specNumber, Literal(spec_number, datatype=XSD.string)),
                           (spec, TDOC.specRelease, Literal(release, datatype=XSD.string)),
                           (spec, TDOC.specInRelease, rel),
                           (spec, TDOC.inReleaseOf, hub),
                           (rel, RDF.type, TDOC.Release),
                           (rel, TDOC.releaseName, Literal(release, datatype=XSD.string))):
                add(triple)
            if ts.get('specVersion') and ts['specVersion'] != 'unknown':
                add((spec, TDOC.specVersion, Literal(ts['specVersion'], datatype=XSD.string)))
            for section in ts['sections']:
                node = TDOC[f"section/{section['sectionId']}"]
                add((node, RDF.type, TDOC.Section))
                add((node, TDOC.sectionNumber,
                           Literal(section['sectionNumber'], datatype=XSD.string)))
                add((node, TDOC.belongsToSpec, spec))
                # 적재기와 같은 정의: Section 의 specNumber 는 소속 release-키 Spec 의 사본이다.
                add((node, TDOC.specNumber, Literal(spec_number, datatype=XSD.string)))
                if section.get('parentSectionId'):
                    add((node, TDOC.parentSection,
                               TDOC[f"section/{section['parentSectionId']}"]))
                if section['level'] == 1:
                    add((spec, TDOC.hasSection, node))
            if functional is not None:
                functional.add_graph(wg, str(path.relative_to(ROOT)), source_graph)
        if paths != sorted(parsed_dir.glob('ts_*_Rel-*.json')):
            raise ValueError(f'{wg}: parsed source list changed during structural audit')
    return sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validate-structure', action='store_true',
                        help='Also run core SHACL/RDFS on the complete structural projection per WG')
    parser.add_argument('--out-dir', type=Path, default=OUT,
                        help='Directory for RDF and structural validation receipts')
    args = parser.parse_args()
    paths = sorted(BASE.rglob('*.jsonld'))
    if not paths:
        raise ValueError('Formal JSON-LD audit requires at least one instance file')
    out = args.out_dir if args.out_dir.is_absolute() else ROOT / args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    datatypes = {TDOC[k]:v for k,v in schema_datatypes().items()}
    object_properties = {TDOC[k] for k in schema_object_properties()}
    schema = Graph().parse(ROOT/'ontology/schema/tdoc-ontology.ttl', format='turtle')
    with closing(FunctionalPropertyAudit(schema)) as functional:
        schema_paths = [ROOT/'ontology/schema/tdoc-ontology.ttl',
                        ROOT/'ontology/schema/tdoc-ontology-shapes.ttl']
        schema_sources = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in schema_paths}
        classes = set(schema.subjects(RDF.type, OWL.Class))
        declared_properties = set().union(*(set(schema.subjects(RDF.type, kind))
            for kind in (OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty)))
        allowed_external_classes = {URIRef('http://xmlns.com/foaf/0.1/Person'), URIRef('http://xmlns.com/foaf/0.1/Organization')}
        records = []
        integrated = {}
        for index,path in enumerate(paths):
            raw = path.read_bytes()
            source_sha = hashlib.sha256(raw).hexdigest()
            data = json.loads(raw)
            graph = require_core_rdf_targets(data)
            phase,wg = path.relative_to(BASE).parts[:2]
            functional.add_graph(wg, str(path.relative_to(ROOT)), graph)
            projection = integrated.setdefault(wg, Graph())
            errors = Counter()
            examples = []
            typed = Counter()
            def issue(kind, triple):
                errors[kind] += 1
                if len(examples) < 20:
                    examples.append({'kind':kind, 'triple':[str(t) for t in triple]})
            for subject,predicate,obj in graph:
                triple = (subject,predicate,obj)
                if predicate == RDF.type:
                    typed[str(obj)] += 1
                    if obj not in classes and obj not in allowed_external_classes:
                        issue('undeclared_class', triple)
                property_issue = property_contract_error(predicate, obj, object_properties,
                                                         datatypes, declared_properties)
                if property_issue:
                    issue(property_issue, triple)
                for term in triple:
                    if isinstance(term, URIRef):
                        if str(term).startswith(('file:', 'http://3gpp.org/ontology/', 'http://example.org/tdoc-ontology')):
                            issue('non_core_or_file_iri', triple)
                        if BAD_IRI.search(str(term)):
                            issue('invalid_iri_characters', triple)
                if predicate in STRUCTURAL or predicate == RDF.type and obj in FOCUS:
                    projection.add(triple)
            records.append({'file':str(path.relative_to(ROOT)), 'nodes':len(data['@graph']),
                            'triples':len(graph), 'typedFocus':dict(typed), 'errors':dict(errors),
                            'examples':examples, 'sha256':source_sha})
            del graph,data,raw
            gc.collect()
            if index%10==0: print(f'parsed {index+1} files', flush=True)
        if not any(record['triples'] for record in records):
            raise ValueError('Formal JSON-LD audit requires at least one RDF triple in its instance files')
        parsed_sources = add_parsed_structural_closure(integrated, functional) if args.validate_structure else {}
        def generation_unchanged():
            return (paths == sorted(BASE.rglob('*.jsonld')) and all(
                hashlib.sha256((ROOT/r['file']).read_bytes()).hexdigest() == r['sha256']
                for r in records) and all(
                hashlib.sha256((ROOT/p).read_bytes()).hexdigest() == sha for p, sha in parsed_sources.items()) and all(
                hashlib.sha256((ROOT/p).read_bytes()).hexdigest() == sha for p, sha in schema_sources.items()))
        if not generation_unchanged():
            raise ValueError('JSON-LD source generation changed during audit; rerun after writers finish')
        texts = {out/f'jsonld_structure_{wg.lower()}.ttl': graph.serialize(format='turtle')
                 for wg, graph in integrated.items()}
        total_errors = Counter()
        for record in records: total_errors.update(record['errors'])
        functional_report = functional.report()
        if functional_report['conflictCount']:
            total_errors['canonical_functional_value_conflict'] += functional_report['conflictCount']
        report = {'files':len(records), 'rawGraphNodes':sum(r['nodes'] for r in records),
                  'sumFileRdfTriples':sum(r['triples'] for r in records),
                  'rdfContractErrors':dict(total_errors), 'records':records,
                  'canonicalFunctionalValues':functional_report,
                  'schemaSources': schema_sources,
                  'directLoaderBaseSources': parsed_sources,
                  'structuralProjection':{wg:{'triples':len(g),'specs':len(set(g.subjects(RDF.type,TDOC.Spec))),
                   'sections':len(set(g.subjects(RDF.type,TDOC.Section)))} for wg,g in integrated.items()}}
        texts[out/'jsonld_rdf_audit.json'] = json.dumps(report, ensure_ascii=False, indent=2)+'\n'
        print(json.dumps({k:v for k,v in report.items()
                          if k not in ('records','canonicalFunctionalValues')}, ensure_ascii=False), flush=True)
        print(f"canonical functional-value conflicts: {functional_report['conflictCount']}", flush=True)
        passed = not total_errors
        texts[out/'jsonld_structure_validation.json'] = None
        if args.validate_structure:
            from dataclasses import asdict
            sys.path.insert(0, str(ROOT/'scripts/common/validation/ontology_verification'))
            from checkers.instances import check_instances
            validations = {}
            with TemporaryDirectory(prefix='spectra-rdf-audit-') as staging:
                for wg in sorted(integrated):
                    target = out/f'jsonld_structure_{wg.lower()}.ttl'
                    staged = Path(staging)/target.name
                    write_text_atomic(staged, texts[target])
                    result = check_instances(
                        staged,
                        ROOT/'ontology/schema/tdoc-ontology.ttl',
                        ROOT/'ontology/schema/tdoc-ontology-shapes.ttl',
                        required_classes=(str(TDOC.Spec),))
                    validations[wg] = asdict(result)
                    print(f'{wg}: {result.message}', flush=True)
            receipt = {
                'scope': 'All current JSON-LD Spec/Section/Release types and structural predicates; '
                         'RAN4/5 direct-loader parsed TS base included; '
                         'complete per-WG structural closure, core SHACL with RDFS inference.',
                'sourceFiles': {r['file']: r['sha256'] for r in records},
                'directLoaderBaseSources': parsed_sources,
                'schemaSha256': hashlib.sha256((ROOT/'ontology/schema/tdoc-ontology.ttl').read_bytes()).hexdigest(),
                'shapesSha256': hashlib.sha256((ROOT/'ontology/schema/tdoc-ontology-shapes.ttl').read_bytes()).hexdigest(),
                'workgroups': validations,
                'rdfContractErrors':dict(total_errors),
                'passed': not total_errors and all(r['passed'] for r in validations.values()),
            }
            receipt['generationUnchanged'] = generation_unchanged()
            receipt['passed'] = receipt['passed'] and receipt['generationUnchanged']
            texts[out/'jsonld_structure_validation.json'] = json.dumps(receipt, ensure_ascii=False, indent=2)+'\n'
            passed = receipt['passed']
        if not generation_unchanged():
            raise ValueError('JSON-LD source generation changed during audit; rerun after writers finish')
        publish_text_set(texts.items())
        if not passed:
            raise SystemExit(1)


if __name__ == '__main__':
    main()
