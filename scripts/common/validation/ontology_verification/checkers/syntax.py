#!/usr/bin/env python3
"""TTL syntax validation using rdflib."""
from pathlib import Path
from dataclasses import dataclass
from typing import Optional
import rdflib


@dataclass
class SyntaxCheckResult:
    """Result of syntax check."""
    passed: bool
    message: str
    class_count: int = 0
    object_property_count: int = 0
    data_property_count: int = 0
    error: Optional[str] = None


def check_syntax(ttl_path: Path) -> SyntaxCheckResult:
    """
    Validate TTL file syntax and count ontology elements.

    Args:
        ttl_path: Path to the TTL file

    Returns:
        SyntaxCheckResult with validation results
    """
    try:
        g = rdflib.Graph()
        g.parse(ttl_path, format='turtle')

        # Count classes (owl:Class) - exclude blank nodes
        class_count = len([s for s in g.subjects(rdflib.RDF.type, rdflib.OWL.Class)
                          if not isinstance(s, rdflib.BNode)])

        # Count object properties (owl:ObjectProperty)
        obj_prop_count = len(list(g.subjects(
            rdflib.RDF.type,
            rdflib.OWL.ObjectProperty
        )))

        # Count data properties (owl:DatatypeProperty)
        data_prop_count = len(list(g.subjects(
            rdflib.RDF.type,
            rdflib.OWL.DatatypeProperty
        )))

        total_props = obj_prop_count + data_prop_count

        if class_count == 0 and total_props == 0:
            return SyntaxCheckResult(
                passed=False,
                message="TTL contains no declared ontology classes or properties",
            )

        return SyntaxCheckResult(
            passed=True,
            message=f"TTL parsed successfully ({class_count} classes, {total_props} properties)",
            class_count=class_count,
            object_property_count=obj_prop_count,
            data_property_count=data_prop_count
        )

    except Exception as e:
        return SyntaxCheckResult(
            passed=False,
            message="TTL parsing failed",
            error=str(e)
        )
