#!/usr/bin/env python3
"""audit_live_semantics.py — audit live roles and asserted core constraints.

Spec: docs/common/process/internal_ontology_guide.md
Ontology: ontology/schema/tdoc-ontology.ttl
Cycle: source-grounded ontology reconciliation, final read-only verification.
배경: declared class and property roles require an independent live readback.
사용: python3 -B scripts/common/ontology/audit_live_semantics.py --output PATH
LLM 호출: 없음. Role compatibility and source truth are assessed separately.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from neo4j import GraphDatabase, Query, READ_ACCESS
from rdflib import Graph, Namespace, RDF, RDFS, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common"))
from common import axis, credentials  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402

T = Namespace("https://w3id.org/spectra#")


def normalize(value):
    return value.replace("_", "").casefold()


def disjoint_type_violations(schema, label_groups):
    """Respect inherited named classes when checking asserted class disjointness."""
    pairs = list(schema.subject_objects(OWL.disjointWith))
    for declaration in schema.subjects(RDF.type, OWL.AllDisjointClasses):
        members = list(Collection(schema, schema.value(declaration, OWL.members)))
        pairs.extend((a, b) for index, a in enumerate(members) for b in members[index + 1:])
    violations = []
    for group in label_groups:
        inherited = set()
        for label in group['labels']:
            inherited.update(schema.transitive_objects(T[label], RDFS.subClassOf))
        for first, second in pairs:
            if first in inherited and second in inherited:
                violations.append(dict(group, disjointClasses=sorted((str(first), str(second)))))
    return violations


def run(wg, schema):
    object_terms = {normalize(str(p).split("#")[-1]): p
                    for p in schema.subjects(RDF.type, OWL.ObjectProperty)}
    data_terms = {str(p).split("#")[-1]: p for p in schema.subjects(RDF.type, OWL.DatatypeProperty)}

    def classes(expr):
        if isinstance(expr, URIRef):
            return {expr}
        head = schema.value(expr, OWL.unionOf)
        if head is None:
            raise ValueError(f"Unsupported role expression: {expr}")
        return set(Collection(schema, head))

    def fits(labels, expr):
        expected = classes(expr)
        if expected & {RDFS.Resource, OWL.Thing}:
            return True
        return any(expected.intersection(schema.transitive_objects(T[label], RDFS.subClassOf))
                   for label in labels)

    with GraphDatabase.driver(axis.bolt_uri(wg), auth=credentials.neo4j_auth(),
                              notifications_min_severity='OFF') as driver:
        with driver.session(default_access_mode=READ_ACCESS) as session:
            edges = session.run(Query("""MATCH (a)-[r]->(b)
                RETURN type(r) AS relation, labels(a) AS sourceLabels,
                       labels(b) AS targetLabels, count(*) AS edges""", timeout=240)).data()
            properties = session.run(Query("""MATCH (a) UNWIND keys(a) AS property
                RETURN property, labels(a) AS sourceLabels, count(*) AS nodes""", timeout=240)).data()
            label_groups = session.run(Query('MATCH (n) RETURN labels(n) AS labels,count(*) AS nodes', timeout=240)).data()
            functional_data_names = [name for name, term in data_terms.items()
                                     if (term, RDF.type, OWL.FunctionalProperty) in schema]
            functional_data = session.run(Query('''MATCH(n) UNWIND keys(n) AS key
                WITH n,key WHERE key IN $keys
                RETURN key,n[key] AS value,elementId(n) AS nodeId,labels(n) AS labels''', timeout=240),
                keys=functional_data_names).data()
            functional_types = {r["relation"]: str(object_terms[normalize(r["relation"])]) for r in edges
                if normalize(r["relation"]) in object_terms and
                (object_terms[normalize(r["relation"])], RDF.type, OWL.FunctionalProperty) in schema}
            functional = session.run(Query("""MATCH (a)-[r]->(b) WHERE type(r) IN $types
                WITH a,$canonical[type(r)] AS relation,count(DISTINCT b) AS targets
                WHERE targets > 1
                RETURN relation, labels(a) AS sourceLabels, elementId(a) AS sourceId, targets
                ORDER BY relation,sourceId""", timeout=240), types=list(functional_types), canonical=functional_types).data()
            asymmetric_types = {row['relation']: str(object_terms[normalize(row['relation'])]) for row in edges
                                if normalize(row['relation']) in object_terms and
                                (object_terms[normalize(row['relation'])], RDF.type, OWL.AsymmetricProperty) in schema}
            irreflexive_types = [row['relation'] for row in edges
                                if normalize(row['relation']) in object_terms and
                                (object_terms[normalize(row['relation'])], RDF.type, OWL.IrreflexiveProperty) in schema]
            irreflexive = session.run(Query('''MATCH(a)-[r]->(a) WHERE type(r) IN $types
                RETURN type(r) AS relation,count(*) AS violations''', timeout=240), types=irreflexive_types).data()
            asymmetric = session.run(Query('''MATCH(a)-[r]->(b)-[reverse]->(a)
                WHERE type(r) IN $types AND type(reverse) IN $types
                  AND $canonical[type(r)]=$canonical[type(reverse)]
                RETURN $canonical[type(r)] AS relation,count(*) AS violations''', timeout=240),
                types=list(asymmetric_types), canonical=asymmetric_types).data()
            structural = session.run(Query("""
                MATCH (s:Section)
                OPTIONAL MATCH (s)-[r]->(sp)
                WHERE type(r) IN ['BELONGS_TO_SPEC','belongsToSpec']
                WITH s,collect(DISTINCT sp) AS specs
                WHERE size(specs) <> 1 OR any(sp IN specs WHERE NOT sp:Spec OR sp.specRelease IS NULL)
                RETURN 'section_requires_one_release_keyed_spec' AS issue,
                       count(*) AS violations, collect(s.sectionId)[..20] AS examples
                UNION ALL
                MATCH (sp:Spec) WHERE sp.specNumber IS NULL OR trim(sp.specNumber)=''
                RETURN 'spec_requires_number' AS issue,count(*) AS violations,
                       collect(elementId(sp))[..20] AS examples
                UNION ALL
                MATCH (sp:Spec) WHERE sp.specRelease IS NOT NULL
                OPTIONAL MATCH (sp)-[h]->(hub)
                WHERE type(h) IN ['IN_RELEASE_OF','inReleaseOf']
                WITH sp,collect(DISTINCT hub) AS hubs
                OPTIONAL MATCH (sp)-[r]->(release)
                WHERE type(r) IN ['SPEC_IN_RELEASE','specInRelease']
                WITH sp,hubs,collect(DISTINCT release) AS releases
                WHERE size(hubs) <> 1 OR size(releases) <> 1
                   OR any(hub IN hubs WHERE NOT hub:Spec OR hub.specRelease IS NOT NULL
                          OR hub.specNumber IS NULL OR hub.specNumber <> sp.specNumber)
                   OR any(release IN releases WHERE NOT release:Release
                          OR release.releaseName IS NULL OR release.releaseName <> sp.specRelease)
                RETURN 'variant_requires_matching_hub_and_release' AS issue,count(*) AS violations,
                       collect(sp.specNumber+' '+sp.specRelease)[..20] AS examples
                UNION ALL
                MATCH (sp:Spec) WHERE sp.specRelease IS NULL
                MATCH (sp)-[r]->() WHERE type(r) IN ['IN_RELEASE_OF','inReleaseOf','SPEC_IN_RELEASE','specInRelease']
                RETURN 'abstract_hub_has_no_variant_edges' AS issue,count(DISTINCT sp) AS violations,
                       collect(DISTINCT sp.specNumber)[..20] AS examples
                UNION ALL
                MATCH (:Spec)-[r]->(s)
                WHERE type(r) IN ['HAS_SECTION','hasSection']
                OPTIONAL MATCH (s)-[p]->()
                WHERE type(p) IN ['PARENT_SECTION','parentSection']
                WITH s,count(p) AS parents WHERE NOT s:Section OR parents > 0
                RETURN 'has_section_targets_top_level_section' AS issue,count(*) AS violations,
                       collect(s.sectionId)[..20] AS examples
                UNION ALL
                MATCH (sp:Spec)
                WITH sp.specNumber AS number,sp.specRelease AS release,count(*) AS nodes
                WHERE nodes > 1
                RETURN 'unique_spec_number_release_key' AS issue,count(*) AS violations,
                       collect(number+' '+coalesce(release,'hub'))[..20] AS examples
                UNION ALL
                MATCH (s:Section)
                WITH s.sectionId AS id,count(*) AS nodes WHERE id IS NULL OR nodes > 1
                RETURN 'unique_nonempty_section_id' AS issue,count(*) AS violations,
                       collect(coalesce(id,'<missing>'))[..20] AS examples
                """, timeout=240)).data()
    role_mismatches, datatype_mismatches, extensions, covered_edges, covered_properties = [], [], [], 0, 0
    for row in edges:
        predicate = object_terms.get(normalize(row["relation"]))
        if predicate is None:
            extensions.append(row)
            continue
        covered_edges += row["edges"]
        for side, role in (("source", RDFS.domain), ("target", RDFS.range)):
            for expr in schema.objects(predicate, role):
                if not fits(row[side + "Labels"], expr):
                    role_mismatches.append(dict(row, predicate=str(predicate), side=side,
                        expected=sorted(map(str, classes(expr)))))
    for row in properties:
        predicate = data_terms.get(row["property"])
        if predicate is None:
            continue
        covered_properties += row["nodes"]
        for expr in schema.objects(predicate, RDFS.domain):
            if not fits(row["sourceLabels"], expr):
                datatype_mismatches.append(dict(row, predicate=str(predicate),
                    expected=sorted(map(str, classes(expr)))))
    disjoint = disjoint_type_violations(schema, label_groups)
    functional_data_violations = [row for row in functional_data
                                 if isinstance(row['value'], list) and len(set(map(str, row['value']))) > 1]
    result = dict(wg=wg, allNodes=sum(row['nodes'] for row in label_groups),
        allEdges=sum(r["edges"] for r in edges), declaredEdges=covered_edges,
        declaredPropertyOccurrences=covered_properties, relationRoleMismatches=role_mismatches,
        datatypeRoleMismatches=datatype_mismatches, functionalTargetViolations=functional,
        extensionGroups=extensions, structuralIntegrityChecks=structural,
        disjointClassViolations=disjoint, functionalDatatypeViolations=functional_data_violations,
        irreflexiveViolations=irreflexive, asymmetricViolations=asymmetric)
    result["passed"] = not (role_mismatches or datatype_mismatches or functional
                             or any(r['violations'] for r in structural)
                             or disjoint or functional_data_violations or irreflexive or asymmetric)
    print(f"{wg}: edges={result['allEdges']}, property occurrences={covered_properties}, "
          f"mismatches={len(role_mismatches)}/{len(datatype_mismatches)}/{len(functional)}, "
          f"structural violations={sum(r['violations'] for r in structural)}", flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--wg", action="append", choices=[f"RAN{i}" for i in range(1, 6)] + ["TSG_RAN"])
    args = parser.parse_args()
    schema_path = ROOT / "ontology/schema/tdoc-ontology.ttl"
    schema = Graph().parse(schema_path)
    workgroups = args.wg or list(axis.wgs_of("RAN")) + ["TSG_RAN"]
    with ThreadPoolExecutor(max_workers=len(workgroups)) as pool:
        results = list(pool.map(lambda wg: run(wg, schema), workgroups))
    report = dict(observedAt=datetime.now(timezone.utc).isoformat(),
        scope="All asserted live property roles, named/inherited disjoint classes, functional object/datatype values, "
              "asymmetric/irreflexive relations and required Spec/Section release integrity; source truth is assessed separately.",
        ontologyVersion=str(schema.value(URIRef("https://w3id.org/spectra"), OWL.versionInfo)),
        workgroups=results, passed=all(r["passed"] for r in results))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(args.output, json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
