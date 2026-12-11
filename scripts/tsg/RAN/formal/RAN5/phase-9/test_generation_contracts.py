"""RAN5의 실제 생성·판정 함수를 서비스 없이 실행하는 회귀 검사."""
import argparse
import ast
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime
import hashlib
import importlib.util
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
sys.path.insert(0, str(ROOT / "scripts/common"))
sys.path.insert(0, str(ROOT / "scripts/tsg/RAN/formal/common"))
from common.atomic_io import write_json_atomic, write_text_atomic
import cr_inputs


def actual(relative, names, env):
    path = HERE / relative
    nodes = [node for node in ast.parse(path.read_text()).body
             if getattr(node, "name", "") in names]
    for node in nodes:
        if isinstance(node, ast.FunctionDef):
            node.decorator_list = []
    exec(compile(ast.Module(nodes, []), str(path), "exec"), env)
    return env


class GenerationContracts(unittest.TestCase):
    def test_tr_identity_and_release_plan_are_checked_before_writes(self):
        loader = actual("qdrant/01_load_qdrant.py", {"_accept_chunks", "generate_point_id"},
                        dict(hashlib=hashlib))
        accept = loader["_accept_chunks"]
        for ids in ([" "], ["x", "x"]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                accept([dict(chunkId=value, text="") for value in ids])
        env = actual("qdrant/02_load_release_points.py", {"_accept_release_plan"},
                     dict(WG="RAN5", p9=types.SimpleNamespace(**loader)))
        group = dict(tr="38.903", sectionNumber="1", releases=["Rel-18"])
        plan = dict(wg="RAN5", trs={"38.903": {"newest": "Rel-19"}},
                    latest_groups=[group], embed_groups=[])
        env["_accept_release_plan"](plan)
        for change in ({"wg": "RAN1"}, {"trs": {}}, {"latest_groups": []},
                       {"embed_groups": [{**group, "newestRel": "Rel-19", "chunks": [{}]}]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                env["_accept_release_plan"]({**plan, **change})

    def test_save_uses_atomic_writer_and_preserves_previous_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            dest = root / "38.903/chunks.json"
            dest.parent.mkdir()
            dest.write_text("previous generation")
            save = actual("tr-parser/01_parse_tr_sections.py", {"save_chunks"},
                          dict(OUTPUT_DIR=root, datetime=datetime, Path=Path,
                               write_json_atomic=write_json_atomic))["save_chunks"]
            with patch("common.atomic_io.os.replace", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    save([], {}, "38.903", {})
            self.assertEqual(dest.read_text(), "previous generation")
            self.assertEqual(list(dest.parent.iterdir()), [dest])
            save([], {}, "38.903", {})
            self.assertEqual(json.loads(dest.read_text())["chunks"], [])

    def test_validation_cannot_promote_partial_or_unlabelled_results(self):
        evaluate = actual("validation/01_validate_search.py", {"evaluate_cq"}, dict(math=math))["evaluate_cq"]
        self.assertEqual(evaluate({}, [dict(sectionId="38.903-1", score=.9)])["status"], "UNVERIFIED_LABELS")
        with self.assertRaises(ValueError):
            evaluate({"expected_section_ids": ["38.903-1"]}, [dict(sectionId="38.903-1", score=float("nan"))])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            root.mkdir(exist_ok=True)
            for status, parsing_status, expected in (("PASS", "OK", 0), ("PARTIAL", "OK", 1),
                                                       ("PASS", "FAIL", 1)):
                config = types.SimpleNamespace(chunks_root=root, output_path=root / "report.json",
                                               collection_name="synthetic", skip_kg=True)
                env = dict(argparse=argparse, Config=lambda **kwargs: config, datetime=datetime,
                           json=json, validate_parsing=lambda cfg: {"status": parsing_status},
                           write_text_atomic=write_text_atomic,
                           phase_b=lambda cfg: ([{"evaluation": {"status": status}}], {status: 1}))
                main = actual("validation/01_validate_search.py", {"main"}, env)["main"]
                with patch.object(sys, "argv", ["validate", "--skip-kg"]), redirect_stdout(io.StringIO()):
                    self.assertEqual(main(), expected)

    def test_cosine_floor_and_expected_id_recall_must_both_pass(self):
        evaluate = actual("validation/01_validate_search.py", {"evaluate_cq"}, dict(math=math))["evaluate_cq"]
        cq = dict(expected_section_ids=["sA", "sB", "sC"], min_score=.4, expected_min_rows=1)
        low = [dict(sectionId="sA", score=.2), dict(sectionId="sB", score=.3),
               dict(sectionId="other", score=.9)]
        self.assertEqual(evaluate(cq, low)["status"], "FAIL")
        boundary = [dict(sectionId="sA", score=.4), dict(sectionId="sB", score=.4)]
        passed = evaluate(cq, boundary)
        self.assertEqual((passed["status"], passed["recall"], passed["qualified_rows"]), ("PASS", .67, 2))
        self.assertEqual(passed["hits"], ["sA", "sB"])
        mixed = [dict(sectionId="sA", score=.4), dict(sectionId="sB", score=.39999)]
        self.assertEqual(evaluate(cq, mixed)["status"], "PARTIAL")
        one_expected = dict(expected_section_ids=["sA"], min_score=.4, expected_min_rows=2)
        self.assertEqual(evaluate(one_expected, boundary[:1])["status"], "PARTIAL")
        enough_rows = [boundary[0], dict(sectionId="other", score=.5)]
        self.assertEqual(evaluate(one_expected, enough_rows)["status"], "PASS")

    def test_cosine_floor_is_independent_of_reranker_and_display_rounding(self):
        evaluate = actual("validation/01_validate_search.py", {"evaluate_cq"}, dict(math=math))["evaluate_cq"]
        cq = dict(expected_section_ids=["sA"], min_score=.4, expected_min_rows=1)
        for bi_score, display, rerank, expected in (
            (.39996, .4, None, "FAIL"), (.4, .4, None, "PASS"),
            (.40001, .4, None, "PASS"), (.1, 100, 100, "FAIL"),
            (.8, -5, -5, "PASS"),
        ):
            with self.subTest(bi_score=bi_score, rerank=rerank):
                row = dict(sectionId="sA", score=display, bi_score=bi_score, rerank_score=rerank)
                self.assertEqual(evaluate(cq, [row])["status"], expected)
                self.assertEqual(row["bi_score"], bi_score)
        self.assertEqual(evaluate(cq, [dict(sectionId="sA", score=.4)])["status"], "PASS")
        with self.assertRaises(ValueError):
            evaluate(cq, [dict(sectionId="sA", score=100, rerank_score=100)])
        for bad in (None, True, "0.4", float("nan"), float("inf"), -float("inf")):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    evaluate(cq, [dict(sectionId="sA", score=.5, bi_score=bad)])
        for bad in (None, True, "0.4", float("nan"), float("inf"), -1.01, 1.01):
            with self.subTest(min_score=bad), self.assertRaises(ValueError):
                evaluate({**cq, "min_score": bad}, [dict(sectionId="sA", score=.5)])
        for bad in (None, True, "1", 1.5, 0, -1):
            with self.subTest(expected_min_rows=bad), self.assertRaises(ValueError):
                evaluate({**cq, "expected_min_rows": bad}, [dict(sectionId="sA", score=.5)])

    def test_actual_search_preserves_cosine_precision_before_optional_reranking(self):
        env = actual("validation/01_validate_search.py", {"SearchClient", "evaluate_cq"}, dict(math=math))
        cls, evaluate = env["SearchClient"], env["evaluate_cq"]
        factory = lambda **kwargs: types.SimpleNamespace(**kwargs)
        modules = {name: types.ModuleType(name) for name in (
            "qdrant_client", "qdrant_client.http", "qdrant_client.http.models",
            "llm_quality", "llm_quality.reranker_module")}
        for name in ("Filter", "FieldCondition", "MatchValue"):
            setattr(modules["qdrant_client.http.models"], name, factory)
        rerank = Mock(side_effect=lambda query, candidates, **kwargs:
                      [{**row, "rerank_score": 100.0} for row in candidates])
        modules["llm_quality.reranker_module"].Reranker = types.SimpleNamespace(
            shared=lambda: types.SimpleNamespace(rerank=rerank))
        cq = dict(expected_section_ids=["sA"], min_score=.4, expected_min_rows=1)
        for use_rerank in (False, True):
            with self.subTest(use_rerank=use_rerank), patch.dict(sys.modules, modules):
                client = cls.__new__(cls)
                client.config = types.SimpleNamespace(top_k=10, rerank_retrieve_k=500,
                    use_rerank=use_rerank, collection_name="synthetic")
                client.embed_query = Mock(return_value=[1.0])
                client.qdrant = types.SimpleNamespace(query_points=Mock(return_value=
                    types.SimpleNamespace(points=[types.SimpleNamespace(
                        score=.39996, payload={"sectionId": "sA"})])))
                rows = client.search("synthetic query")
                self.assertEqual(rows[0]["bi_score"], .39996)
                self.assertEqual(rows[0]["score"], 100.0 if use_rerank else .4)
                self.assertEqual(evaluate(cq, rows)["status"], "FAIL")
                query = client.qdrant.query_points.call_args.kwargs
                self.assertEqual(query["limit"], 500 if use_rerank else 10)
                self.assertEqual(query["query_filter"].must_not[0].key, "releaseAware")
        rerank.assert_called_once()

    def test_phase_b_consumes_registered_cosine_floor(self):
        env = actual("validation/01_validate_search.py", {"evaluate_cq", "phase_b"}, dict(math=math, json=json))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cq.json"
            path.write_text(json.dumps({"questions": [{
                "cq_id": "synthetic", "query": "synthetic query", "min_score": .4,
                "expected_min_rows": 1, "expected_section_ids": ["sA", "sB", "sC"]}]}))
            for score, expected in ((.39996, "FAIL"), (.4, "PASS")):
                with self.subTest(score=score):
                    client = types.SimpleNamespace(get_count=Mock(return_value=2), search=Mock(return_value=[
                        dict(sectionId="sA", score=.4, bi_score=score),
                        dict(sectionId="sB", score=.4, bi_score=score)]))
                    env["SearchClient"] = lambda config: client
                    with redirect_stdout(io.StringIO()):
                        rows, stats = env["phase_b"](types.SimpleNamespace(cq_path=path))
                    self.assertEqual(rows[0]["evaluation"]["status"], expected)
                    self.assertEqual(stats[expected], 1)
                    client.search.assert_called_once_with("synthetic query", filter_field=None, filter_value=None)

    def test_actual_phase_b_rejects_multiple_or_nonobject_filters_before_search(self):
        path = HERE / "validation/01_validate_search.py"
        name = "_ran5_tr_filter_contract"
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {name: module}), patch.object(sys, "path", list(sys.path)):
            spec.loader.exec_module(module)
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                chunk_path = root / "chunks/38.903/chunks.json"
                chunk_path.parent.mkdir(parents=True)
                chunk_path.write_text(json.dumps([dict(trNumber="38.903", sectionId="38.903-1",
                    trTitle="Synthetic TR", trVersion="1.0.0", text="Synthetic source", tokenCount=3)]))
                cq_path = root / "questions.json"
                report = root / "report.json"
                report.write_bytes(b"previous search report")
                config = module.Config(cq_path=cq_path, output_path=report,
                    chunks_root=root / "chunks", skip_kg=True)
                base = dict(cq_id="synthetic", query="synthetic", expected_section_ids=["38.903-1"])
                client = Mock()
                client.get_count.return_value = 1
                client.search.return_value = [dict(sectionId="38.903-1", score=.9)]
                with patch.object(module, "SearchClient", return_value=client) as constructor, \
                        patch.object(module, "Config", return_value=config), \
                        patch.object(sys, "argv", ["validate", "--skip-kg"]), \
                        patch("socket.socket.connect", side_effect=AssertionError("network blocked")), \
                        redirect_stdout(io.StringIO()):
                    for filters in (None, [], "specReleases", {"specReleases": "Rel-19", "trNumber": "38.903"}):
                        with self.subTest(filters=filters):
                            cq_path.write_text(json.dumps({"questions": [base, {**base, "filter": filters}]}))
                            before = cq_path.read_bytes(), chunk_path.read_bytes()
                            with self.assertRaisesRegex(ValueError, "filter"):
                                module.phase_b(config)
                            with self.assertRaisesRegex(ValueError, "filter"):
                                module.main()
                            constructor.assert_not_called()
                            client.search.assert_not_called()
                            self.assertEqual(report.read_bytes(), b"previous search report")
                            self.assertEqual((cq_path.read_bytes(), chunk_path.read_bytes()), before)
                    for filters, field, value in (({}, None, None), ({"specReleases": "Rel-19"}, "specReleases", "Rel-19")):
                        with self.subTest(filters=filters):
                            cq_path.write_text(json.dumps({"questions": [{**base, "filter": filters}]}))
                            client.search.reset_mock()
                            rows, _stats = module.phase_b(config)
                            self.assertEqual(rows[0]["evaluation"]["status"], "PASS")
                            client.search.assert_called_once_with("synthetic", filter_field=field, filter_value=value)

    def test_cr_reader_is_closed_and_partial_parse_preserves_old_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            meta = root / "absent.json"
            old = root / "output/ran5_cr_chunks.json"
            old.parent.mkdir()
            old.write_text("previous generation")
            files = [(root / "good.docx", ""), (root / "bad.docx", "")]
            form = types.SimpleNamespace(tdoc_number="R5-1", spec_number="38.903", release="Rel-19")
            reader = types.SimpleNamespace(read=Mock(side_effect=[(form, ("body", [], False, False), None, False),
                                                                 (None, None, "damaged CR", False)]), close=Mock())
            attachments = types.SimpleNamespace(NO_FORM_KEY="noForm", recorded_attachments=lambda p: [],
                recorded_no_form=lambda p: [], split_unidentified=lambda *args:
                ({"tsg_direct": [], "folder_attachment": []}, []))
            modules = {
                "tdoc_body_source_metadata": types.SimpleNamespace(validate_source_selection=lambda *args: None),
                "tdoc_source_supplements": types.SimpleNamespace(validated_records=lambda *args: []),
                "tdoc_supplement_vectors": types.SimpleNamespace(parse_cr_supplements=lambda *args: [])}
            env = dict(PROJECT_ROOT=root, WG="RAN5", PHASE4_META=meta, INPUT_DIR=root,
                OUTPUT_DIR=old.parent, Counter=Counter, Path=Path, sys=sys,
                cr_identity=types.SimpleNamespace(CRIdentity=lambda *args: types.SimpleNamespace(
                    recorded=lambda p: False, record=lambda p: None)), _name_tdoc=None,
                cr_other_wg=types.SimpleNamespace(collect=lambda wg: (files, [], [])),
                cr_attachments=attachments, cr_inputs=cr_inputs,
                re=__import__("re"), _Reader=lambda: reader, _FOLDER_TDOC_RE=None,
                generate_cr_chunks=lambda *args, **kw: [types.SimpleNamespace(strategy="A", tdoc_number="R5-1")])
            main = actual("../phase-8/cr-parser/01_parse_cr_chunks.py", {"main"}, env)["main"]
            with patch.dict(sys.modules, modules), redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 1)
            reader.close.assert_called_once()
            reader.close.reset_mock()
            reader.read.side_effect = KeyboardInterrupt
            with patch.dict(sys.modules, modules), redirect_stdout(io.StringIO()), self.assertRaises(KeyboardInterrupt):
                main()
            reader.close.assert_called_once()
            self.assertEqual(old.read_text(), "previous generation")
            self.assertEqual(list(old.parent.iterdir()), [old])


if __name__ == "__main__":
    unittest.main()
