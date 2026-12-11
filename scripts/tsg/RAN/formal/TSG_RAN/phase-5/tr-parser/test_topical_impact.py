"""Regression checks for the TSG_RAN qualified topical-candidate boundary."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
PARSER = Path(__file__).resolve().parent
sys.path.insert(0, str(PARSER))
import impact_evidence_contract as contract


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


G = module("topical_generator_test", PARSER / "06_generate_grounded_jsonld.py")
L = module("topical_loader_test", PARSER.parent / "neo4j/02_load_grounded_impact.py")


def mapping():
    return {"edges": [{"trNumber": "38.805", "impactsSpec": "38.413", "wg": "RAN3",
        "impactType": "TopicalCandidate", "affectedSection": "9.3.1.125",
        "confidence": "medium", "impactDescription": "A topical retrieval candidate.",
        "provenance": {"sourceTrSectionId": "38.805-1", "sourceTrSectionTitle": "Scope",
                       "targetChunkId": "38.413-9.3.1.125-001", "cosineScore": 0.626}}]}


class TopicalImpactTests(unittest.TestCase):
    def test_candidate_cannot_become_a_causal_edge(self):
        nodes, _ = G.generate(mapping(), {"path": "mapping.json", "sha256": "a"*64})
        impact = nodes[0]
        self.assertEqual(impact["tdoc:evidenceStatus"], "pending")
        self.assertEqual(impact["tdoc:candidateImpactsSpec"], "spec:38.413")
        self.assertEqual(impact["tdoc:evidenceLocator"], "/edges/0")
        self.assertNotIn("tdoc:impactsSpec", impact)
        self.assertNotIn("tdoc:impactsSection", impact)
        self.assertEqual(impact["tdoc:evidenceSha256"], "a"*64)

    def test_missing_provenance_is_rejected(self):
        data = mapping()
        data["edges"][0].pop("provenance")
        with self.assertRaises(ValueError):
            G.generate(data)

    def test_empty_population_is_rejected(self):
        with self.assertRaises(ValueError):
            G.generate({"edges": []})

    def test_duplicate_merge_identity_is_rejected(self):
        data = mapping()
        data["edges"].append(copy.deepcopy(data["edges"][0]))
        with self.assertRaises(SystemExit):
            G.generate(data)

    def test_source_generation_and_serialization_are_bound(self):
        with tempfile.TemporaryDirectory(prefix="spectra-topical-test-") as directory:
            root = Path(directory)
            source, output = root / "mapping.json", root / "output.jsonld"
            source.write_text(json.dumps(mapping()), encoding="utf-8")
            record = G.source_record(root, source)
            nodes, _ = G.generate(mapping(), record)
            document = L.canonical_document({"@graph": nodes}, wg="TSG_RAN")
            output.write_text(json.dumps(document), encoding="utf-8")
            with patch.object(L, "PROJECT_ROOT", root), patch.object(L, "MAPPING_PATH", source), patch.object(L, "JSONLD_PATH", output):
                self.assertEqual(len(L.load_jsonld()), 2)
                changed = mapping()
                changed["edges"][0]["provenance"]["cosineScore"] = 0.9
                source.write_text(json.dumps(changed), encoding="utf-8")
                with self.assertRaises(ValueError):
                    L.load_jsonld()
                source.write_text(json.dumps(mapping()), encoding="utf-8")
                document["@graph"][0]["tdoc:evidenceStatus"] = "source_verified"
                output.write_text(json.dumps(document), encoding="utf-8")
                with self.assertRaises(ValueError):
                    L.load_jsonld()

    def test_json_snapshot_hashes_the_bytes_that_were_parsed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.json"
            original = b'{"documents": [{"trNumber": "38.999"}]}'
            source.write_bytes(original)
            read_bytes = Path.read_bytes

            def replace_after_read(path):
                data = read_bytes(path)
                if path == source:
                    source.write_bytes(b'{"documents": []}')
                return data

            with patch.object(Path, "read_bytes", replace_after_read):
                document, record = contract.json_snapshot(root, source)
            self.assertEqual(document["documents"][0]["trNumber"], "38.999")
            self.assertEqual(record["sha256"], hashlib.sha256(original).hexdigest())
            self.assertEqual(record["size_bytes"], len(original))

    def test_loaded_pack_retains_the_verified_read(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            parsed = contract.parsed_path(root)
            parsed.parent.mkdir(parents=True)
            parsed.write_text(json.dumps({"documents": [{"trNumber": "38.999"}]}))
            packs = root / "packs"
            started = contract.begin_build(root, packs)
            pack = packs / "38.999.json"
            pack.write_text(json.dumps({"trNumber": "38.999", "checked": True}))
            contract.finish_build(root, packs, started)
            read_bytes = Path.read_bytes

            def replace_after_read(path):
                data = read_bytes(path)
                if path == pack:
                    pack.write_text(json.dumps({"trNumber": "38.999", "checked": False}))
                return data

            with patch.object(Path, "read_bytes", replace_after_read):
                values, _ = contract.load_packs(root, packs)
            self.assertTrue(values[0]["checked"])
            with self.assertRaisesRegex(ValueError, "SHA"):
                contract.load_packs(root, packs)

    def test_live_drift_fails_before_mutation(self):
        with patch.object(L, "snapshot", return_value={"nodes": [], "edges": []}):
            with self.assertRaisesRegex(ValueError, "changed after"):
                L.reconcile(None, [], {"nodes": [{"new": True}], "edges": []}, "x")


if __name__ == "__main__":
    unittest.main()
