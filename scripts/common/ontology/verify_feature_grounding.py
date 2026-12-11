#!/usr/bin/env python3
"""Read back the reviewed Feature graph and validate its actual RDF evidence.

Spec: operations rulebook §3/§4; core ontology 7.
Cycle: current graph → exact endpoint closure → RDF/SHACL and semantic invariants.
사용: python3 scripts/common/ontology/verify_feature_grounding.py
LLM 호출: 없음. Database access is read-only.
"""
from __future__ import annotations
from collections import Counter
import json
import sys
from datetime import datetime, timezone
from rdflib import Graph,RDF,URIRef,Namespace
from pyshacl import validate
from load_feature_grounding import ROOT,LOG,load_manifest,axis,credentials,GraphDatabase,READ_ACCESS
import ontology.rdf_mapping as export
sys.path.insert(0,str(ROOT/'scripts/common/validation/ontology_verification'))
from checkers.instances import normalize_string_literals
from feature_grounding import current_capability_definitions
from common.atomic_io import write_text_atomic


def check_feature_population(names, catalog):
    names = list(names)
    expected = {feature['name'] for feature in catalog['features']}
    if len(names) != len(expected) or set(names) != expected:
        raise ValueError('Feature identities differ from the current catalog')


def run():
    manifest,fragments,catalog=load_manifest()
    core=Namespace('https://w3id.org/spectra#');sh=Namespace('http://www.w3.org/ns/shacl#')
    schema=Graph().parse(ROOT/'ontology/schema/tdoc-ontology.ttl')
    shapes=Graph().parse(ROOT/'ontology/schema/tdoc-ontology-shapes.ttl')
    # This bounded closure contains Feature, evidence and actual typed endpoints.
    # It deliberately has no full Section/Spec base graph. Those unrelated
    # target classes are removed from this focused validation, not fabricated.
    target_classes={core[x] for x in ['Feature','FeatureAssertion','EvidenceAssertion','EvidenceFragment',
        'RRCParameter','CapabilityItem','Procedure','PerformanceRequirement','ConformanceTest']}
    for shape,target in list(shapes.subject_objects(sh.targetClass)):
        if target not in target_classes:shapes.remove((shape,sh.targetClass,target))
    summary={'checkedAt':datetime.now(timezone.utc).isoformat(),'sourceAssertions':len(manifest['assertions']),
        'sourceFragmentsValidated':len(fragments),'scope':'Actual Feature/evidence graph plus exact typed relation endpoints; focused core shapes, RDFS ontology inference. Section/Spec base graph is outside this bounded closure.', 'workgroups':{}}
    all_assertions=set();g=Graph()
    for wg in axis.wgs_of('RAN'):
        nodes={};rels=[]
        with GraphDatabase.driver(axis.bolt_uri(wg),auth=credentials.neo4j_auth()) as driver:
            with driver.session(default_access_mode=READ_ACCESS) as session:
                rows=session.run('''MATCH(n) WHERE n:Feature OR n:CapabilityItem OR n:FeatureAssertion
                    OPTIONAL MATCH(n)-[r]->(m)
                    RETURN elementId(n) AS id,labels(n) AS labs,properties(n) AS p,
                    collect(CASE WHEN r IS NULL THEN null ELSE {type:type(r),target:elementId(m),labs:labels(m),p:properties(m)} END) AS rs''').data()
                check_feature_population(
                    (row['p'].get('featureName') or row['p'].get('name')
                     for row in rows if 'Feature' in row['labs']), catalog)
                for row in rows:
                    nodes[row['id']]=(row['labs'],row['p'])
                    for r in row['rs']:
                        nodes[r['target']]=(r['labs'],r['p']);rels.append((row['id'],r['type'],r['target']))
                # Typed protocol/IE endpoints bring their real source links.
                # Their absence from a one-hop Feature closure is not evidence
                # that the operational graph lacks those required relations.
                for row in session.run('''MATCH(n)-[r:definedInSection]->(s)
                    WHERE elementId(n) IN $ids
                    RETURN elementId(n) AS id,type(r) AS type,elementId(s) AS sid,
                        labels(s) AS labs,properties(s) AS p''',ids=list(nodes)):
                    nodes[row['sid']]=(row['labs'],row['p'])
                    rels.append((row['id'],row['type'],row['sid']))
                # EvidenceFragment has no outgoing edge but all its incoming
                # hasEvidence endpoints are already included above.
                actual=session.run('MATCH(a:FeatureAssertion) RETURN a.assertionId AS id,a.kind AS kind').data()
                all_assertions.update(r['id'] for r in actual)
                cap_count=session.run('MATCH(c:CapabilityItem) RETURN count(c)').single()[0]
                definitions=current_capability_definitions()
                cap_sources=session.run('''MATCH(c:CapabilityItem) OPTIONAL MATCH(c)-[:definedInSection]->(s)
                    RETURN c.capabilityItemName AS name,c.release AS release,
                        c.qualifierChunkId AS chunk,collect(s.sectionId) AS sections''').data()
                missing_definitions=sum(c['name'] not in definitions for c in cap_sources)
                source_mismatches=sum(not c['chunk'] or c['name'] not in definitions or
                    c['sections']!=['38.306-'+str(c['release'])+'-'+definitions[c['name']]['section']]
                    for c in cap_sources)
                unbridged=session.run('MATCH(c:CapabilityItem) WHERE NOT(c)-[:definedByIE]->(:RRCParameter) RETURN count(c)').single()[0]
                obsolete=session.run('MATCH(:Feature)-[r:REPLACED_BY|HAS_COMPONENT_SECTION]->() RETURN count(r)').single()[0]
                invalid=session.run('''MATCH(a:FeatureAssertion) WHERE a.evidenceStatus<>'source_verified' OR NOT(a)-[:hasEvidence]->(:EvidenceFragment)
                    OR NOT(a)-[:assertionSubject]->() OR NOT(a)-[:assertionObject]->() RETURN count(a)''').single()[0]
        iri={}
        for eid,(labs,props) in nodes.items():
            labs=[lab for lab in labs if lab in export.LIFECYCLE_ORDER]
            if not labs:raise ValueError('Unsupported actual semantic endpoint')
            iri[eid]=export.add_node(g,wg,labs,props,contract='core')[0]
        for a,t,b in rels:g.add((iri[a],export.core_relationship_predicate(t),iri[b]))
        if unbridged or obsolete or invalid or missing_definitions or source_mismatches:raise ValueError('Semantic live invariant failed '+wg)
        summary['workgroups'][wg]={'features':sum('Feature' in labs for labs,p in nodes.values()),
            'capabilities':cap_count,'unbridgedCapabilities':unbridged,'obsoleteBroadOrReplacementEdges':obsolete,
            'capabilitiesWithoutSourceDefinitions':missing_definitions,'capabilitySourceSectionMismatches':source_mismatches,
            'incompleteAssertions':invalid,'assertions':len(actual),'assertionKinds':dict(Counter(r['kind'] for r in actual))}
    missing={r['assertionId'] for r in manifest['assertions']}-all_assertions
    if missing:raise ValueError('Manifest assertions missing from live graph: '+str(len(missing)))
    for assertion in g.subjects(RDF.type,core.FeatureAssertion):
        subject=g.value(assertion,core.assertionSubject)
        obj=g.value(assertion,core.assertionObject)
        predicate=URIRef(str(g.value(assertion,core.assertionPredicateIRI)))
        if (subject,predicate,obj) not in g:raise ValueError('Qualified claim has no actual direct relation')
    check_feature_population(
        (str(g.value(node, core.featureName)) for node in set(g.subjects(RDF.type, core.Feature))), catalog)
    for graph in (g,schema,shapes):normalize_string_literals(graph)
    conforms,report,detail=validate(g,shacl_graph=shapes,ont_graph=schema,inference='rdfs',advanced=True)
    summary.update({'globallyPresentAssertions':len(all_assertions),'triples':len(g),
        'globalFeatureConcepts':len(set(g.subjects(RDF.type,core.Feature))),
        'typedFeatureAssertions':len(set(g.subjects(RDF.type,core.FeatureAssertion))),
        'typedEvidenceFragments':len(set(g.subjects(RDF.type,core.EvidenceFragment))),
        'shaclConforms':bool(conforms),'shaclResults':len(list(report.subjects(RDF.type,sh.ValidationResult)))})
    LOG.mkdir(parents=True, exist_ok=True)
    write_text_atomic(LOG/'feature_grounding_rdf_validation.json', json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    write_text_atomic(LOG/'feature_grounding_rdf_validation.txt', detail)
    # A compact graph is reproducible from the current DB and manifest; retaining
    # the summary and original source evidence avoids a duplicate body export.
    print(json.dumps(summary,ensure_ascii=False))
    if not conforms:raise ValueError('Focused Feature/evidence RDF validation failed')
    return summary


if __name__=='__main__':run()
