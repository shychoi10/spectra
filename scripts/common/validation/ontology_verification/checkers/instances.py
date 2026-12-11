"""Execute local SHACL against instance data with measured target coverage."""
from dataclasses import dataclass, field
from pathlib import Path

from rdflib import Graph, RDF, RDFS, Namespace, URIRef

SH = Namespace("http://www.w3.org/ns/shacl#")


# Load the uniquely named shared utility without importing a top-level
# `validation` package; Phase-10 also has a distinct package with that name.
import sys
_common_root = Path(__file__).resolve().parents[3]
if str(_common_root) not in sys.path:
    sys.path.insert(0, str(_common_root))
from common.rdf_terms import normalize_string_literals


@dataclass
class InstanceCheckResult:
    passed: bool
    message: str
    data_triples: int = 0
    focus_nodes: int = 0
    focus_counts: dict[str, int] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    report: str = ""


def _focus_nodes(data: Graph, schema: Graph, shapes: Graph) -> tuple[set, dict]:
    """Count targets supported by input triples, before inference adds types.

    The ontology supplies class inheritance; its schema triples are never
    counted as instance evidence. Domain inference alone cannot turn an input
    using a different instance vocabulary into successful target coverage.
    """
    hierarchy = schema + data
    focus = set()
    counts = {}
    for shape in set(shapes.subjects(RDF.type, SH.NodeShape)):
        nodes = set()
        for target_class in shapes.objects(shape, SH.targetClass):
            descendants = {target_class}
            pending = [target_class]
            while pending:
                for child in hierarchy.subjects(RDFS.subClassOf, pending.pop()):
                    if child not in descendants:
                        descendants.add(child)
                        pending.append(child)
            for cls in descendants:
                nodes.update(data.subjects(RDF.type, cls))
        for prop in shapes.objects(shape, SH.targetSubjectsOf):
            nodes.update(data.subjects(prop, None))
        for prop in shapes.objects(shape, SH.targetObjectsOf):
            nodes.update(data.objects(None, prop))
        for node in shapes.objects(shape, SH.targetNode):
            if any(data.triples((node, None, None))) or any(data.triples((None, None, node))):
                nodes.add(node)
        counts[str(shape)] = len(nodes)
        focus.update(nodes)
    return focus, counts


def check_instances(
    data_path: Path,
    ttl_path: Path,
    shapes_path: Path,
    *,
    required_classes: tuple[str, ...] = (),
) -> InstanceCheckResult:
    """Validate an RDF file; fail on empty input, empty targets or missing scope."""
    result = InstanceCheckResult(False, "Instance validation did not complete")
    try:
        from pyshacl import validate

        data = normalize_string_literals(Graph().parse(data_path))
        schema = normalize_string_literals(Graph().parse(ttl_path, format="turtle"))
        shapes = normalize_string_literals(Graph().parse(shapes_path, format="turtle"))
        result.data_triples = len(data)
        focus, result.focus_counts = _focus_nodes(data, schema, shapes)
        result.focus_nodes = len(focus)
        if not data:
            result.issues.append("Instance data contains no RDF triples")
        if not focus:
            result.issues.append("Instance data reaches zero SHACL focus nodes; check namespace and scope")
        for class_iri in required_classes:
            cls = URIRef(class_iri)
            if not any(shapes.subjects(SH.targetClass, cls)):
                result.issues.append(f"Required class has no targetClass shape: {class_iri}")
            elif not any(node in focus for node in data.subjects(RDF.type, cls)):
                result.issues.append(f"Required class has no typed instance in the input: {class_iri}")
        if result.issues:
            result.message = "Instance coverage failed"
            return result
        conforms, _, report = validate(
            data,
            shacl_graph=shapes,
            ont_graph=schema,
            inference="rdfs",
            do_owl_imports=False,
            meta_shacl=True,
        )
        result.passed = bool(conforms)
        result.report = str(report)
        result.message = (
            f"SHACL {'conforms' if conforms else 'violations'} "
            f"({len(focus)} input focus nodes, {len(data)} input triples; RDFS inference)"
        )
        if not conforms:
            result.issues.append(str(report))
    except Exception as exc:
        result.message = "Instance validation failed"
        result.issues.append(f"{type(exc).__name__}: {exc}")
    return result
