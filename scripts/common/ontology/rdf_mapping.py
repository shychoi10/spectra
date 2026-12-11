#!/usr/bin/env python3
"""rdf_mapping.py — Shared RDF identities, literals and graph mapping.

Spec: docs/common/process/internal_ontology_guide.md
Ontology: ontology/schema/tdoc-ontology.ttl
Cycle: current graph properties → canonical RDF nodes and predicates.
Uses the core schema declarations without database access or artifact writes.
LLM 호출: 없음
"""
from __future__ import annotations

import hashlib
import json
from urllib.parse import quote

from rdflib import RDF, XSD, Graph, Literal, Namespace, URIRef

from ontology.jsonld_context import schema_datatypes, schema_object_properties


SPECTRA = Namespace("https://w3id.org/spectra#")
EXTENSION = Namespace("https://w3id.org/spectra/extension#")
LIFECYCLE_LABELS = [
    "Tdoc", "CR", "LS", "Summary", "SessionNotes",
    "Resolution", "Agreement", "Conclusion", "WorkingAssumption",
    "Spec", "Section", "TSTable", "TSFigure",
    "TechnicalReport", "TRImpact",
    "Meeting", "Company", "Contact", "WorkingGroup",
    "AgendaItem", "CRPack", "WorkItem", "Release",
    "Figure", "Table", "Chart",
    "RRCParameter", "CapabilityItem", "Procedure",
    "PerformanceRequirement", "ConformanceTest", "Feature",
]
CORE_EVIDENCE_LABELS = ["FeatureAssertion", "DecisionDisposition", "EvidenceFragment", "EvidenceAssertion", "SourceUnit"]
LIFECYCLE_ORDER = {label: i for i, label in enumerate(LIFECYCLE_LABELS + CORE_EVIDENCE_LABELS)}


def safe_id(label: str, raw_id) -> str:
    s = str(raw_id) if raw_id is not None else "anon"
    # Encode the raw identifier once. In particular, a literal '%' must differ
    # from an encoded slash, and a space must differ from an original underscore.
    return quote(s, safe=":@!$'()*+,;=-._~")


def node_iri(wg: str, label: str, raw_id) -> URIRef:
    return URIRef(f"https://w3id.org/spectra/inst/{wg}/{label}/{safe_id(label, raw_id)}")


def pick_id(label: str, props: dict) -> str:
    # Prefer .id, then class-specific id field, then tdocNumber, then hash.
    if label == "SourceUnit":
        identity = [props.get(k) for k in ("specNumber", "sectionNumber", "sourceUnitTitle")]
        if not all(identity):
            raise ValueError("SourceUnit requires its source specification, clause and title")
        return "source_" + hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
    evidence_key = {"FeatureAssertion": "assertionId", "DecisionDisposition": "dispositionId",
                    "EvidenceFragment": "evidenceId", "EvidenceAssertion": "assertionId"}.get(label)
    if evidence_key:
        value = props.get(evidence_key) or props.get("id")
        if not value:
            raise ValueError(f"{label} requires stable {evidence_key}")
        return str(value)
    for key in ("id", f"{label[0].lower()}{label[1:]}Id", "tdocNumber",
                "tableId", "figureId", "resolutionId", "sectionId"):
        if key in props and props[key] not in (None, ""):
            return str(props[key])
    payload = json.dumps(props, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"), default=str)
    return "anon_" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def canonical_label(labs: list[str]) -> str:
    """Pick the rdfs:subClassOf-family root label for a node's canonical IRI.

    Roots precede their subclasses in LIFECYCLE_LABELS, so the smallest
    LIFECYCLE_ORDER index is the family root. Choosing one stable label per
    node (independent of which label is being iterated) guarantees a single
    canonical IRI per live node, so the loader receives each node exactly once
    with all of its rdf:type triples on one subject.
    """
    return min(labs, key=lambda l: LIFECYCLE_ORDER[l])


def core_literal(name: str, value, *, datatypes: dict | None = None) -> Literal:
    """Use the declared datatype and reject malformed lexical values."""
    datatype = (schema_datatypes() if datatypes is None else datatypes).get(name)
    # RDF 1.1 simple strings have datatype xsd:string. Using their canonical
    # simple-literal form also agrees with SHACL enumeration/hasValue terms.
    literal = Literal(str(value)) if datatype == XSD.string else Literal(value, datatype=datatype)
    if literal.ill_typed:
        raise ValueError(f"Invalid {name} value for {datatype}: {value!r}")
    return literal


def core_relationship_predicate(rel: str) -> URIRef:
    """Resolve schema spelling, including acronyms, while retaining extensions."""
    if rel == "wasDerivedFrom":
        return URIRef("http://www.w3.org/ns/prov#wasDerivedFrom")
    terms = {name.replace("_", "").lower(): name for name in schema_object_properties()}
    name = terms.get(rel.replace("_", "").lower())
    if name is not None:
        return SPECTRA[name]
    return EXTENSION[rel]


def add_node(g: Graph, wg: str, labs: list[str], props: dict,
             *, contract: str = "core") -> tuple[URIRef, int]:
    if contract not in {"core", "release"}:
        raise ValueError(f"Unknown RDF contract: {contract}")
    props = dict(props)
    if contract == "core" and "Feature" in labs:
        name = props.get("featureName") or props.get("name")
        if not name or (props.get("name") and props["name"] != name):
            raise ValueError("Feature requires one consistent canonical name")
        props["featureName"] = name
    label = canonical_label(labs)
    nid = (props["featureName"] if contract == "core" and label == "Feature"
           else pick_id(label, props))
    subj = (URIRef("https://w3id.org/spectra/feature/" + safe_id(label, nid))
            if contract == "core" and label == "Feature" else node_iri(wg, label, nid))
    before = len(g)
    for lab in labs:
        g.add((subj, RDF.type, SPECTRA[lab]))
    datatypes = schema_datatypes() if contract == "core" else {}
    for k, v in props.items():
        if k.startswith("_"):  # internal cypher backref helpers
            continue
        if v is None or v == "":
            continue
        pred = (SPECTRA[k] if contract == "release" or k in datatypes else EXTENSION[k])
        if isinstance(v, list):
            for vi in v:
                if vi is None or vi == "":
                    continue
                g.add((subj, pred, core_literal(k, vi, datatypes=datatypes) if contract == "core" else Literal(vi)))
        else:
            g.add((subj, pred, core_literal(k, v, datatypes=datatypes) if contract == "core" else Literal(v)))
    return subj, len(g) - before


def add_unloaded_disposition_references(g: Graph, wg: str, references: list,
                                       tdoc_iris: dict) -> None:
    """Retain source references after real relationship endpoints are exported."""
    for subject, number in references:
        if g.value(subject, SPECTRA.dispositionTarget) is None:
            target = tdoc_iris.get(number, node_iri(wg, "Tdoc", "tdoc:" + number))
            g.add((subject, SPECTRA.dispositionTarget, target))
