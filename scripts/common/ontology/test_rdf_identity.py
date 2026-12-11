"""Synthetic RDF identities retain distinct raw identifiers without DB access."""
from pathlib import Path
import sys
import unittest
from urllib.parse import unquote

from rdflib import Graph, RDF

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ontology import rdf_mapping


class RDFIdentityTests(unittest.TestCase):
    def test_escaped_characters_and_literal_escape_sequences_remain_distinct(self):
        identifiers = ["a b", "a_b", "a/b", "a%2Fb", "a#b", "a%23b",
                       "a?b", "a%3Fb", "a&b", "a%26b", "절 1", 'a"b', "a\\b"]
        encoded = [rdf_mapping.safe_id("Tdoc", value) for value in identifiers]
        self.assertEqual(len(set(encoded)), len(identifiers))
        self.assertEqual([unquote(value) for value in encoded], identifiers)
        self.assertEqual(rdf_mapping.safe_id("Tdoc", "tdoc:R1-1234567"),
                         "tdoc:R1-1234567")

    def test_distinct_nodes_survive_serialization_and_repeated_export(self):
        graph = Graph()
        subjects = []
        for value in ("a b", "a_b", "a/b", "a%2Fb"):
            subject, _ = rdf_mapping.add_node(graph, "RAN1", ["Tdoc"],
                                               {"id": value, "tdocNumber": value})
            subjects.append(subject)
        rdf_mapping.add_node(graph, "RAN1", ["Tdoc"], {"id": "a b", "tdocNumber": "a b"})
        self.assertEqual(len(set(graph.subjects(RDF.type, rdf_mapping.SPECTRA.Tdoc))), 4)
        restored = Graph().parse(data=graph.serialize(format="turtle"), format="turtle")
        self.assertEqual(set(restored), set(graph))
        self.assertEqual(len(set(subjects)), 4)


if __name__ == "__main__":
    unittest.main()
