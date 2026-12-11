#!/usr/bin/env python3
"""test_ts_reference_hubs.py — RAN2/3의 실제 Spec hub 참조 계약을 검증한다.

Spec: docs/common/process/internal_install_guide.md 선택 규격 구축.
Ontology: referencesSpec는 추상 Spec hub, belongsToSpec는 Release variant를 가리킨다.
Cycle: 합성 JSON-LD → native validator 전체 검사 → native loader의 적재 인자.
배경: 여러 Release를 선택해도 TS 번호 참조를 보존하고 기존 Release 검사를 유지한다.
사용: python -B -m unittest discover -s scripts/tsg/RAN/formal/common -p test_ts_reference_hubs.py
LLM 호출: 없음. 네트워크·DB·모델 없이 임시 입력과 적재 세션 대역을 사용한다.
"""
from __future__ import annotations

import ast
from contextlib import redirect_stdout
from copy import deepcopy
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "scripts/common"))
from ontology.jsonld_context import canonical_document, SPECTRA_NAMESPACE  # noqa: E402

FORMAL = ROOT / "scripts/tsg/RAN/formal"
WGS = ("RAN2", "RAN3")


def validator_for(wg):
    path = FORMAL / wg / "phase-3/ts-parser/validate_ts_jsonld.py"
    spec = importlib.util.spec_from_file_location("reference_hub_validator_" + wg, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def loader_functions(wg):
    # 실제 적재 함수를 읽되 import 시 DB 자격증명·드라이버를 준비하지 않는다.
    path = FORMAL / wg / "phase-3/neo4j/01_load_ts_structure.py"
    names = {"parse_spec_ref", "reference_spec_number", "load_references_spec"}
    constants = {"_SPEC_REF_RE", "_SPEC_HUB_REF_RE"}
    nodes = [node for node in ast.parse(path.read_text()).body
             if (isinstance(node, ast.FunctionDef) and node.name in names)
             or (isinstance(node, ast.Assign) and any(
                 isinstance(target, ast.Name) and target.id in constants for target in node.targets))]
    env = {"re": re, "BATCH_SIZE": 2}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
    return SimpleNamespace(**{name: env[name] for name in names})


def hub_document(numbers=("38.331", "38.300")):
    return canonical_document({"@graph": [
        {"@id": "tdoc:spec/" + number.replace(".", "_"), "@type": "tdoc:Spec",
         "tdoc:specNumber": number, "tdoc:specTitle": "Selected " + number}
        for number in numbers]})


def fixture(root, wg, target_release="Rel-19"):
    pairs = [("38.331", "Rel-18"), ("38.300", target_release)]
    sections, extensions = [], []
    for number, release in pairs:
        identity = "tdoc:spec/" + number.replace(".", "_") + "/" + release
        section_id = number + "-" + release + "-1"
        sections.append({"@id": "tdoc:section/" + section_id, "@type": "Section",
            "sectionId": section_id, "sectionNumber": "1", "sectionTitle": "Scope",
            "specNumber": number, "level": 1, "isVoid": False, "belongsToSpec": identity})
        extensions.append({"@id": identity, "@type": "Spec", "specNumber": number,
            "specRelease": release, "specVersion": release[4:] + ".0.0",
            "specInRelease": "tdoc:release/" + release.replace("-", "_"),
            "inReleaseOf": "tdoc:spec/" + number.replace(".", "_"),
            "hasSection": ["tdoc:section/" + section_id]})
    documents = {"sections.jsonld": canonical_document({"@graph": sections}),
        "spec_extensions.jsonld": canonical_document({"@graph": extensions}),
        "ts_tables.jsonld": canonical_document({"@graph": []}),
        "ts_figures.jsonld": canonical_document({"@graph": []})}
    summary = {"total": {"sections": 2, "tables": 0, "figures": 0, "spec_releases": 2},
        "per_spec_release": {number + "_" + release: {"sections": 1} for number, release in pairs}}
    output = root / "ontology/output/tsg/RAN/formal"
    instances = output / "instances/phase-3" / wg / "release-aware"
    parsed = output / "parsed_ts" / wg
    instances.mkdir(parents=True)
    parsed.mkdir(parents=True)
    summary_path = parsed / "parse_summary_release.json"
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    hubs_path = output / "instances/phase-1" / wg / "selected-specs/TS/specs.jsonld"
    hubs_path.parent.mkdir(parents=True)
    hubs_path.write_text(json.dumps(hub_document()), encoding="utf-8")
    return documents, instances, summary_path, hubs_path


def run_validator(module, root, wg, documents, instances, hubs_path=None):
    for name, document in documents.items():
        (instances / name).write_text(json.dumps(document), encoding="utf-8")
    argv = ["validator", "--wg", wg]
    if hubs_path is not None:
        argv += ["--reference-hubs", str(hubs_path)]
    output = io.StringIO()
    with patch.object(module, "PROJECT_ROOT", root), patch.object(sys, "argv", argv), redirect_stdout(output):
        try:
            module.main()
        except SystemExit as result:
            return result.code, output.getvalue()
    raise AssertionError("native validator must exit with its validation result")


class ReferenceHubs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.validators = {wg: validator_for(wg) for wg in WGS}

    def test_explicit_actual_hub_preserves_mixed_release_reference(self):
        for wg in WGS:
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                docs, instances, _, hubs = fixture(root, wg)
                docs["sections.jsonld"]["@graph"][0]["referencesSpec"] = ["tdoc:spec/38_300"]
                self.assertEqual(run_validator(self.validators[wg], root, wg, docs, instances)[0], 1)
                code, output = run_validator(self.validators[wg], root, wg, docs, instances, hubs)
                self.assertEqual(code, 0, output)
                self.assertIn("verified abstract hubs", output)

    def test_default_same_release_variant_stays_valid(self):
        for wg in WGS:
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                docs, instances, _, hubs = fixture(root, wg, "Rel-18")
                docs["sections.jsonld"]["@graph"][0]["referencesSpec"] = ["tdoc:spec/38_300/Rel-18"]
                for hub_input in (None, hubs):
                    code, output = run_validator(self.validators[wg], root, wg, docs, instances, hub_input)
                    self.assertEqual(code, 0, output)

    def test_hub_input_keeps_variant_release_and_target_checks(self):
        for wg in WGS:
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                docs, instances, _, hubs = fixture(root, wg)
                for reference in ("tdoc:spec/38_300/Rel-19", "tdoc:spec/38_300/Rel-18",
                                  "tdoc:spec/38_999", "tdoc:spec/38.300"):
                    docs["sections.jsonld"]["@graph"][0]["referencesSpec"] = [reference]
                    for hub_input in (None, hubs):
                        with self.subTest(reference=reference, explicit=hub_input is not None):
                            code, output = run_validator(self.validators[wg], root, wg, docs, instances, hub_input)
                            self.assertEqual(code, 1, output)
                            self.assertIn("referencesSpec integrity", output)

    def test_hub_input_preserves_other_native_gates(self):
        for wg in WGS:
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                base, instances, summary, hubs = fixture(root, wg)
                base["sections.jsonld"]["@graph"][0]["referencesSpec"] = ["tdoc:spec/38_300"]
                for field, value, message in (
                    ("belongsToSpec", "tdoc:spec/38_300/Rel-19", "belongsToSpec release !="),
                    ("referencesSection", ["tdoc:section/38.300-Rel-19-1"], "cross-release reference edges"),
                    ("specNumber", "38.999", "Section specNumber missing or != owner"),
                    ("level", 2, "without parentSection"),
                ):
                    docs = deepcopy(base)
                    docs["sections.jsonld"]["@graph"][0][field] = value
                    code, output = run_validator(self.validators[wg], root, wg, docs, instances, hubs)
                    self.assertEqual(code, 1, output)
                    self.assertIn(message, output)
                counts = json.loads(summary.read_text())
                counts["total"]["sections"] += 1
                summary.write_text(json.dumps(counts), encoding="utf-8")
                code, output = run_validator(self.validators[wg], root, wg, base, instances, hubs)
                self.assertEqual(code, 1, output)
                self.assertIn("Sections count", output)

    def test_only_canonical_release_blind_unique_spec_hubs_are_proof(self):
        base = hub_document()
        cases = {}
        for label, key, value in (
            ("type", "@type", "tdoc:Release"),
            ("id", "@id", "tdoc:spec/38_999"),
            ("variant_id", "@id", "tdoc:spec/38_331/Rel-18"),
            ("number", "tdoc:specNumber", "38.999"),
            ("duplicate_alias", "specNumber", "38.331"),
            ("release", "specRelease", "Rel-18"),
            ("prefixed_release", "tdoc:specRelease", None),
            ("variant_hub", "inReleaseOf", "tdoc:spec/38_331"),
            ("release_node", "tdoc:specInRelease", "tdoc:release/Rel_18"),
        ):
            document = deepcopy(base)
            document["@graph"][0][key] = value
            cases[label] = document
        duplicate = deepcopy(base)
        duplicate["@graph"].append(deepcopy(duplicate["@graph"][0]))
        cases["duplicate"] = duplicate
        cases["empty"] = {**base, "@graph": []}
        wrong_context = deepcopy(base)
        wrong_context["@context"]["tdoc"] = "https://example.invalid/"
        cases["context"] = wrong_context
        hidden_release = deepcopy(base)
        hidden_release["@context"]["hiddenRelease"] = {"@id": SPECTRA_NAMESPACE + "specRelease"}
        hidden_release["@graph"][0]["hiddenRelease"] = "Rel-18"
        cases["rdf_release"] = hidden_release
        hidden_number = deepcopy(base)
        hidden_number["@context"]["tdoc:specNumber"] = {"@id": SPECTRA_NAMESPACE + "specTitle"}
        cases["rdf_number"] = hidden_number
        for wg in WGS:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "specs.jsonld"
                path.write_text(json.dumps(base), encoding="utf-8")
                self.assertEqual(self.validators[wg].load_reference_hubs(path),
                                 {"tdoc:spec/38_331", "tdoc:spec/38_300"})
                for label, document in cases.items():
                    with self.subTest(wg=wg, malformed=label):
                        path.write_text(json.dumps(document), encoding="utf-8")
                        with self.assertRaises(ValueError):
                            self.validators[wg].load_reference_hubs(path)

    def test_invalid_explicit_file_fails_even_without_hub_references(self):
        for wg in WGS:
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                docs, instances, _, hubs = fixture(root, wg)
                hubs.write_text("{}", encoding="utf-8")
                code, output = run_validator(self.validators[wg], root, wg, docs, instances, hubs)
                self.assertEqual(code, 1, output)
                self.assertIn("invalid --reference-hubs", output)

    def test_native_loader_sends_hub_and_variant_to_same_existing_hub(self):
        for wg in WGS:
            with self.subTest(wg=wg):
                loader = loader_functions(wg)
                calls = []

                def run(query, *, batch):
                    calls.append((query, batch))
                    return SimpleNamespace(single=lambda: {"cnt": len(batch)})

                section = "38.331-Rel-18-1"
                for target in ("tdoc:spec/38_300", "tdoc:spec/38_300/Rel-18", "tdoc:spec/38_300/Rel-19"):
                    result = loader.load_references_spec(SimpleNamespace(run=run),
                        [{"sectionId": section, "referencesSpec": [target]}])
                    self.assertEqual(result, 1)
                    query, batch = calls[-1]
                    self.assertEqual(batch, [{"srcId": section, "specNum": "38.300"}])
                    self.assertIn("WHERE sp.specRelease IS NULL", query)
                    self.assertIn("MERGE (src)-[:REFERENCES_SPEC]->(sp)", query)
                self.assertEqual(loader.reference_spec_number("tdoc:spec/38_101-1"), "38.101-1")
                for invalid in ("tdoc:spec/38.300", "tdoc:spec/38_300/trailing", "spec:38_300"):
                    with self.assertRaises(ValueError):
                        loader.reference_spec_number(invalid)
                with self.assertRaises(ValueError):
                    loader.parse_spec_ref("tdoc:spec/38_300")
                self.assertEqual(loader.parse_spec_ref("tdoc:spec/38_300/Rel-19"), ("38.300", "Rel-19"))


if __name__ == "__main__":
    unittest.main()
