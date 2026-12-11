#!/usr/bin/env python3
"""Structural validation for TTL ontology."""
from pathlib import Path
from dataclasses import dataclass, field
from typing import Set, List
import rdflib
from rdflib import RDF, RDFS, OWL, XSD


@dataclass
class StructureCheckResult:
    """Result of structure check."""
    passed: bool
    message: str
    classes: Set[str] = field(default_factory=set)
    object_properties: Set[str] = field(default_factory=set)
    data_properties: Set[str] = field(default_factory=set)
    issues: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def check_structure(ttl_path: Path) -> StructureCheckResult:
    """
    Validate structural integrity of TTL ontology.

    Checks:
    1. Inverse property symmetry (A inverseOf B → B inverseOf A)
    2. Domain/Range consistency
    3. Orphan classes (no properties reference them)
    4. Missing rdfs:label
    5. Datatype property range validity

    Args:
        ttl_path: Path to the TTL file

    Returns:
        StructureCheckResult with validation results
    """
    try:
        g = rdflib.Graph()
        g.parse(ttl_path, format='turtle')

        issues = []
        warnings = []

        # Collect all classes (exclude blank nodes)
        classes = set()
        for s in g.subjects(RDF.type, OWL.Class):
            if isinstance(s, rdflib.BNode):
                continue
            local_name = str(s).split('#')[-1] if '#' in str(s) else str(s).split('/')[-1]
            classes.add(local_name)

        # Collect all object properties
        object_properties = set()
        for s in g.subjects(RDF.type, OWL.ObjectProperty):
            local_name = str(s).split('#')[-1] if '#' in str(s) else str(s).split('/')[-1]
            object_properties.add(local_name)

        # Collect all data properties
        data_properties = set()
        for s in g.subjects(RDF.type, OWL.DatatypeProperty):
            local_name = str(s).split('#')[-1] if '#' in str(s) else str(s).split('/')[-1]
            data_properties.add(local_name)

        # Check 1: Inverse property symmetry (warnings for best practice)
        inverse_warnings = _check_inverse_symmetry_warnings(g)
        warnings.extend(inverse_warnings)

        # Check 2: Domain/Range references valid classes
        domain_range_issues = _check_domain_range(g, classes)
        issues.extend(domain_range_issues)

        # Check 3: Classes without rdfs:label (warning only)
        label_warnings = _check_labels(g)
        warnings.extend(label_warnings)

        # Check 4: Datatype property range validity
        datatype_issues = _check_datatype_ranges(g)
        issues.extend(datatype_issues)

        # Check 5: Orphan classes
        orphan_warnings = _check_orphan_classes(g, classes)
        warnings.extend(orphan_warnings)

        passed = len(issues) == 0

        if passed:
            message = f"Structure valid ({len(classes)} classes, {len(object_properties)} obj props, {len(data_properties)} data props)"
            if warnings:
                message += f", {len(warnings)} warning(s)"
        else:
            message = f"Structure issues: {len(issues)} error(s), {len(warnings)} warning(s)"

        return StructureCheckResult(
            passed=passed,
            message=message,
            classes=classes,
            object_properties=object_properties,
            data_properties=data_properties,
            issues=issues,
            warnings=warnings
        )

    except Exception as e:
        return StructureCheckResult(
            passed=False,
            message=f"Structure check failed: {str(e)}",
            issues=[str(e)]
        )


def _check_inverse_symmetry_warnings(g: rdflib.Graph) -> List[str]:
    """Check for inverse property declarations that could be more explicit (warnings)."""
    warnings = []

    for s, p, o in g.triples((None, OWL.inverseOf, None)):
        if isinstance(s, rdflib.BNode) or isinstance(o, rdflib.BNode):
            continue  # Anonymous inverse expressions are not named property pairs.
        reverse_exists = (o, OWL.inverseOf, s) in g
        if not reverse_exists:
            s_name = str(s).split('#')[-1] if '#' in str(s) else str(s).split('/')[-1]
            o_name = str(o).split('#')[-1] if '#' in str(o) else str(o).split('/')[-1]
            warnings.append(f"Best practice: {o_name} could explicitly declare inverseOf {s_name}")

    return warnings


def _check_domain_range(g: rdflib.Graph, valid_classes: Set[str]) -> List[str]:
    """Check named and composite local class references by their complete IRIs.

    External vocabularies may supply classes without copying their declarations
    into this graph. Local references, including datatype-property domains and
    members of union/intersection expressions, must resolve locally.
    """
    issues = []
    declared = {c for c in g.subjects(RDF.type, OWL.Class) if isinstance(c, rdflib.URIRef)}
    local_namespaces = {str(rdflib.namespace.split_uri(c)[0]) for c in declared}

    def check_class(node, context, visiting):
        if isinstance(node, rdflib.URIRef):
            if any(str(node).startswith(ns) for ns in local_namespaces) and node not in declared:
                issues.append(f"{context} references undeclared local class: {node}")
            return
        if node in visiting:
            issues.append(f"{context} contains a cyclic class expression")
            return
        visiting = visiting | {node}
        for predicate in (OWL.unionOf, OWL.intersectionOf):
            for head in g.objects(node, predicate):
                cells = set()
                while head != RDF.nil:
                    if head in cells:
                        issues.append(f"{context} contains a cyclic RDF class list")
                        break
                    cells.add(head)
                    members, tails = list(g.objects(head, RDF.first)), list(g.objects(head, RDF.rest))
                    if len(members) != 1 or len(tails) != 1:
                        issues.append(f"{context} contains an incomplete RDF class list")
                        break
                    check_class(members[0], context, visiting)
                    head = tails[0]
        for complement in g.objects(node, OWL.complementOf):
            check_class(complement, context, visiting)

    object_props = set(g.subjects(RDF.type, OWL.ObjectProperty))
    data_props = set(g.subjects(RDF.type, OWL.DatatypeProperty))
    for prop in object_props | data_props:
        predicates = (RDFS.domain, RDFS.range) if prop in object_props else (RDFS.domain,)
        for predicate in predicates:
            for node in g.objects(prop, predicate):
                check_class(node, f"Property {prop} {predicate}", set())
    return issues


def _check_labels(g: rdflib.Graph) -> List[str]:
    """Check for missing rdfs:label on classes (warning only)."""
    warnings = []

    for cls in g.subjects(RDF.type, OWL.Class):
        if isinstance(cls, rdflib.BNode):
            continue

        cls_name = str(cls).split('#')[-1] if '#' in str(cls) else str(cls).split('/')[-1]
        labels = list(g.objects(cls, RDFS.label))
        if not labels:
            warnings.append(f"Class {cls_name} has no rdfs:label")

    return warnings


def _check_datatype_ranges(g: rdflib.Graph) -> List[str]:
    """Check that datatype properties have valid XSD ranges."""
    issues = []

    valid_datatypes = {
        str(XSD.string), str(XSD.integer), str(XSD.int), str(XSD.float),
        str(XSD.double), str(XSD.boolean), str(XSD.date), str(XSD.dateTime),
        str(XSD.time), str(XSD.decimal), str(XSD.anyURI), str(XSD.nonNegativeInteger),
        str(XSD.positiveInteger), str(XSD.gYear), str(XSD.gYearMonth)
    }

    for prop in g.subjects(RDF.type, OWL.DatatypeProperty):
        prop_name = str(prop).split('#')[-1] if '#' in str(prop) else str(prop).split('/')[-1]

        ranges = list(g.objects(prop, RDFS.range))
        if not ranges:
            continue

        for range_val in ranges:
            range_str = str(range_val)
            if range_str not in valid_datatypes and not range_str.startswith(str(RDFS)):
                issues.append(f"Property {prop_name} has non-XSD range: {range_str}")

    return issues


def _check_orphan_classes(g: rdflib.Graph, classes: Set[str]) -> List[str]:
    """Check for classes not referenced by any property domain/range."""
    warnings = []

    referenced_classes = set()

    # Collect classes referenced in domain/range
    for prop in g.subjects(RDF.type, OWL.ObjectProperty):
        for domain in g.objects(prop, RDFS.domain):
            _collect_class_refs(g, domain, referenced_classes)
        for range_val in g.objects(prop, RDFS.range):
            _collect_class_refs(g, range_val, referenced_classes)

    for prop in g.subjects(RDF.type, OWL.DatatypeProperty):
        for domain in g.objects(prop, RDFS.domain):
            _collect_class_refs(g, domain, referenced_classes)

    # Also consider subClassOf relationships
    for s, p, o in g.triples((None, RDFS.subClassOf, None)):
        if not isinstance(s, rdflib.BNode):
            s_name = str(s).split('#')[-1] if '#' in str(s) else str(s).split('/')[-1]
            referenced_classes.add(s_name)
        if not isinstance(o, rdflib.BNode):
            o_name = str(o).split('#')[-1] if '#' in str(o) else str(o).split('/')[-1]
            referenced_classes.add(o_name)

    for cls in classes:
        if cls not in referenced_classes:
            is_parent = False
            for s, p, o in g.triples((None, RDFS.subClassOf, None)):
                if not isinstance(o, rdflib.BNode):
                    o_name = str(o).split('#')[-1] if '#' in str(o) else str(o).split('/')[-1]
                    if o_name == cls:
                        is_parent = True
                        break

            if not is_parent:
                warnings.append(f"Class {cls} is not referenced by any property or hierarchy")

    return warnings


def _collect_class_refs(g: rdflib.Graph, node, referenced: Set[str]):
    """Collect class references from a node (handles union classes)."""
    if isinstance(node, rdflib.BNode):
        union_list = g.value(node, OWL.unionOf)
        if union_list:
            _collect_from_list(g, union_list, referenced)
    else:
        name = str(node).split('#')[-1] if '#' in str(node) else str(node).split('/')[-1]
        referenced.add(name)


def _collect_from_list(g: rdflib.Graph, list_node, referenced: Set[str]):
    """Collect items once; malformed cycles are reported by domain/range checks."""
    visited = set()
    while list_node and list_node != RDF.nil and list_node not in visited:
        visited.add(list_node)
        first = g.value(list_node, RDF.first)
        if first and not isinstance(first, rdflib.BNode):
            name = str(first).split('#')[-1] if '#' in str(first) else str(first).split('/')[-1]
            referenced.add(name)
        list_node = g.value(list_node, RDF.rest)
