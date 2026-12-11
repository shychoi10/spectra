#!/usr/bin/env python3
"""Report metadata aggregation and actual producer wiring, without DB/model calls."""
import ast
import argparse
import json
import math
import re
import sys
import tempfile
import time
import unittest
from collections import defaultdict
from contextlib import closing, redirect_stdout
from dataclasses import dataclass, field
from datetime import datetime
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from report_source_metadata import (
    company_tdoc_counts,
    new_vdb_observations,
    observe_vdb_call,
    vdb_observation_state,
    vdb_observation_note,
    observe_vdb_stage_failure,
)
from report_text import strip_math_markup


# 실제 공통 함수를 사용하며 생성기 AST에서는 DB·모델 초기화만 제외한다.
OBSERVATION_HELPERS = {
    "_new_vdb_observations": new_vdb_observations,
    "_observe_vdb_call": observe_vdb_call,
    "_vdb_observation_state": vdb_observation_state,
    "_vdb_observation_note": vdb_observation_note,
    "_observe_vdb_stage_failure": observe_vdb_stage_failure,
}


ROWS_WI = [
    {"tdocNumber": "R1-1", "companies": ["Acme Ltd", "Beta"]},
    {"tdocNumber": "R1-1", "companies": ["Acme"]},
    {"tdocNumber": "R1-2", "companies": ["Acme"]},
]
ROWS_AGENDA = [{"tdocNumber": "R1-1", "companies": ["Gamma"]}]


def canonical(name):
    return "Acme" if name in {"Acme", "Acme Ltd"} else None


class VdbObservationTests(unittest.TestCase):
    def test_collection_input_and_execution_state_are_independent(self):
        first = new_vdb_observations(["fixture_a", "fixture_b"])
        second = new_vdb_observations(["fixture_a"])
        observe_vdb_call(first, "fixture_a", "query", lambda: [])
        self.assertEqual(set(first), {"fixture_a", "fixture_b"})
        self.assertEqual(vdb_observation_state(first["fixture_a"]), "성공")
        self.assertEqual(vdb_observation_state(first["fixture_b"]), "미실행")
        self.assertEqual(vdb_observation_state(second["fixture_a"]), "미실행")
        self.assertIn("정상 조회 1/1회", vdb_observation_note(first, "fixture_a"))
        self.assertIn("미실행", vdb_observation_note(None, "another_collection"))

    def test_original_failure_and_interrupt_propagate_without_exception_text(self):
        for error in (OSError("private credential"), KeyboardInterrupt("private credential")):
            with self.subTest(error=type(error).__name__):
                observations = new_vdb_observations(["fixture"])
                with self.assertRaises(type(error)) as raised:
                    observe_vdb_call(observations, "fixture", "embedding", MagicMock(side_effect=error))
                self.assertIs(raised.exception, error)
                self.assertEqual(observations["fixture"]["embedding_failures"], 1)
                self.assertEqual(observations["fixture"]["error_types"], [type(error).__name__])
                self.assertNotIn("private credential", json.dumps(observations))

    def test_stage_interruption_marks_only_active_and_not_yet_run_sources(self):
        observations = new_vdb_observations(["first", "second", "third"])
        observe_vdb_call(observations, "first", "query", lambda: [])
        observe_vdb_stage_failure(observations, "second", OSError("private address"))
        self.assertEqual(vdb_observation_state(observations["first"]), "성공")
        self.assertEqual(observations["first"]["blocked_by"], "")
        self.assertEqual(vdb_observation_state(observations["second"]), "실패")
        self.assertEqual(observations["third"]["blocked_by"], "선행 검색 중단 (OSError)")
        self.assertNotIn("private address", vdb_observation_note(observations, "second"))


class CompanyActivityTests(unittest.TestCase):
    def test_distinct_identity_aliases_and_joint_submitters(self):
        rows = ROWS_WI + ROWS_AGENDA + [
            {"tdocNumber": "", "companies": ["Nobody"]},
            {"tdocNumber": "R1-3", "companies": "Beta"},
            {"tdocNumber": "R1-4", "companies": [None, " "]},
        ]
        self.assertEqual(company_tdoc_counts(rows, canonical),
                         {"Acme": 2, "Beta": 2, "Gamma": 1})

    def test_both_actual_extractors_populate_company_activity(self):
        # Execute only the production extractor definition with mocked query
        # callbacks. This avoids importing credentials, clients, or embeddings.
        for filename in ("generate_feature_decision_report.py",
                         "generate_modulation_decision_report.py"):
            with self.subTest(producer=filename):
                path = Path(__file__).with_name(filename)
                tree = ast.parse(path.read_text(encoding="utf-8"))
                function = next(n for n in tree.body
                                if isinstance(n, ast.FunctionDef) and n.name == "extract_kg_data")
                query_names = {n.id for n in ast.walk(function)
                               if isinstance(n, ast.Name) and n.id.startswith("fetch_")}
                query_rows = {name: [] for name in query_names}
                query_rows["fetch_6g_tdocs_by_workitem"] = ROWS_WI
                query_rows["fetch_6g_tdocs_by_agenda"] = ROWS_AGENDA
                driver = MagicMock()
                session = driver.session.return_value.__enter__.return_value
                session.execute_read.side_effect = lambda name, *args: query_rows[name]
                namespace = {name: name for name in query_names}
                namespace.update(get_neo4j_driver=lambda: driver, _company_to_label=canonical)
                exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
                data = namespace["extract_kg_data"](["RAN1#test"])
                self.assertEqual(data["company_tdoc_counts"], {"Acme": 2, "Beta": 1, "Gamma": 1})
                driver.close.assert_called_once()
                self.assertEqual(len(data["all_6g_tdocs"]), 2)


class BlockReportSourceTests(unittest.TestCase):
    @staticmethod
    def helpers():
        path = Path(__file__).with_name("generate_block_report.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                     and node.name in {"_repair_agreement_ids", "_build_tiered_cr_text"}]
        namespace = {"re": re}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), namespace)
        return namespace

    def test_shortened_citation_requires_one_source_and_whole_identifier(self):
        repair = self.helpers()["_repair_agreement_ids"]
        first, second = "AGR-121-11.3.1-003", "AGR-122-11.3.1-003"
        short = "AGR-11.3.1-003"
        self.assertEqual(repair(f"[{short}]", [first]), f"[{first}]")
        self.assertEqual(repair(f"[{short}]", [first, second]), f"[{short}]")
        self.assertEqual(repair(f"[{short}]", [second, first]), f"[{short}]")
        for text in (first, f"other-{short}", f"{short}-extra", f"{short}0"):
            with self.subTest(text=text):
                self.assertEqual(repair(text, [first]), text)

    def test_target_cr_context_discloses_display_limit(self):
        rows = [{"crNumber": f"R1-{index}"} for index in range(21)]
        text, count = self.helpers()["_build_tiered_cr_text"]({"target": rows})
        self.assertEqual(count, 21)
        self.assertIn("상위 20/21건 표시", text)
        self.assertIn("**R1-19**", text)
        self.assertNotIn("**R1-20**", text)

    def test_both_math_converters_preserve_operators_and_arguments(self):
        samples = {
            r'$\overline{x}$': r'\overline{x}',
            r'$\sout{old}$': r'\sout{old}',
            r'$\frac{a}{b}$': r'\frac{a}{b}',
            r'$\alpha$': r'\alpha',
            r'$a \leq b$': r'a \leq b',
            r'$N_{1}^{2}$': 'N_(1)^(2)',
            r'$\mathrm{RI} = 2$': 'RI = 2',
            r'$\frac{a_{1}}{b^{2}}$': r'\frac{a_(1)}{b^(2)}',
            r'price \$5 and item\_id': 'price $5 and item_id',
            "plain text and '0'": "plain text and '0'",
        }
        for filename in ('generate_block_report.py', 'generate_csi_port_report.py'):
            path = Path(__file__).with_name(filename)
            function = next(node for node in ast.parse(path.read_text(encoding='utf-8')).body
                            if isinstance(node, ast.FunctionDef) and node.name == '_strip_latex')
            namespace = {'strip_math_markup': strip_math_markup}
            exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), 'exec'), namespace)
            for source, expected in samples.items():
                with self.subTest(producer=filename, source=source):
                    self.assertEqual(namespace['_strip_latex'](source), expected)


class BlockGenerationBoundaryTests(unittest.TestCase):
    """Run the actual block producer; substitute only external transports."""

    @staticmethod
    def producer():
        from common.atomic_io import write_text_atomic
        path = Path(__file__).with_name("generate_block_report.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        constants = {"_VDB_QUERY_CONFIG_KEYS", "_SPEC_TAG_BY_COLLECTION",
                     "_SECTION_TITLE_KEYWORDS", "_VDB_LABEL_MAP"}
        body = [node for node in tree.body
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)) or
                isinstance(node, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id in constants
                    for target in node.targets)]
        driver, client = MagicMock(), MagicMock()
        session = driver.session.return_value.__enter__.return_value

        class Rows(list):
            def single(self):
                return self[0] if self else None

        def run(query, **kwargs):
            if "AS cnt" in query:
                return Rows([{"cnt": 0}])
            if "AS canonicalMeeting" in query:
                return Rows([{"meeting": "RAN1#122", "canonicalMeeting": "RAN1#122", "meetingInt": 122}])
            return Rows()

        session.run.side_effect = run
        session.execute_read.side_effect = lambda function, *args: function(session, *args)
        client.query_points.return_value = SimpleNamespace(points=[])
        namespace = dict(
            argparse=argparse, json=json, math=math, re=re, sys=sys, time=time, Path=Path,
            datetime=datetime, closing=closing, READ_ACCESS="READ",
            GraphDatabase=SimpleNamespace(driver=MagicMock(return_value=driver)),
            credentials=SimpleNamespace(neo4j_auth=MagicMock(return_value=("fixture", "fixture"))),
            NEO4J_URI="bolt://fixture.invalid",
            QdrantClient=MagicMock(return_value=client),
            Filter=SimpleNamespace, FieldCondition=SimpleNamespace, MatchValue=SimpleNamespace,
            embed_query_local=MagicMock(return_value=[0.0]), get_ts_terms=lambda key: [],
            write_text_atomic=write_text_atomic,
            strip_math_markup=strip_math_markup,
        )
        exec(compile(ast.Module(body=body, type_ignores=[]), str(path), "exec"), namespace)
        namespace["actual_llm_call"] = namespace["_llm_call"]
        namespace["_llm_call"] = MagicMock(side_effect=AssertionError("empty evidence reached agent"))
        return namespace, driver, client, session

    @staticmethod
    def fixture(namespace, directory, **options):
        config = {
            "name": "Fixture block", "short_name": "Fixture", "chain": "RX",
            "neo4j_regex": ".*fixture.*", "vdb_queries": {
                key: ["fixture"] for key in ("tdoc_chunks", "ts_sections", "cr_chunks", "tr_sections")},
        }
        config_path = Path(directory) / "blocks.json"
        config_path.write_text(json.dumps({"blocks": {"RX-D": config}}), encoding="utf-8")
        namespace["CONFIG_PATH"] = config_path
        namespace["DEFAULT_OUTPUT_DIR"] = Path(directory) / "reports"
        args = SimpleNamespace(no_llm=True, no_vectordb=False, output_dir=None)
        vars(args).update(options)
        return config, args

    def test_actual_collection_empty_results_and_source_header(self):
        for skip in (False, True):
            with self.subTest(skip=skip), tempfile.TemporaryDirectory() as directory:
                namespace, driver, client, session = self.producer()
                _, args = self.fixture(namespace, directory, no_vectordb=skip)
                with redirect_stdout(StringIO()):
                    path = namespace["generate_one_block"]("RX-D", "RAN1#122", args)
                report = Path(path).read_text(encoding="utf-8")
                driver.close.assert_called_once()
                driver.session.assert_called_once_with(default_access_mode="READ")
                self.assertIn("| 블록 관련 Agreement | 0건", report)
                self.assertNotIn("VectorDB 4개 컬렉션", report)
                if skip:
                    client.close.assert_not_called()
                    client.query_points.assert_not_called()
                    self.assertIn("VectorDB 검색 건너뜀", report)
                else:
                    client.close.assert_called_once()
                    self.assertIn("VectorDB 검색 결과 0건", report)
                    queries = [call.kwargs["query"] for call in client.query_points.call_args_list]
                    self.assertTrue(queries)
                namespace["_llm_call"].assert_not_called()

    def test_kg_failure_or_interrupt_closes_driver_without_publication(self):
        for stage in ("session", "query"):
            for error in (OSError, KeyboardInterrupt):
                with self.subTest(stage=stage, error=error), tempfile.TemporaryDirectory() as directory:
                    namespace, driver, client, session = self.producer()
                    _, args = self.fixture(namespace, directory)
                    target = driver.session if stage == "session" else session.run
                    target.side_effect = error("fixture")
                    with redirect_stdout(StringIO()), self.assertRaises(error):
                        namespace["generate_one_block"]("RX-D", "RAN1#122", args)
                    driver.close.assert_called_once()
                    namespace["QdrantClient"].assert_not_called()
                    self.assertFalse(namespace["DEFAULT_OUTPUT_DIR"].exists())

    def test_vdb_failure_or_interrupt_closes_both_without_empty_fallback(self):
        for stage in ("connect", "embed", "query"):
            for error in (OSError, KeyboardInterrupt):
                with self.subTest(stage=stage, error=error), tempfile.TemporaryDirectory() as directory:
                    namespace, driver, client, session = self.producer()
                    _, args = self.fixture(namespace, directory)
                    target = {"connect": client.get_collections,
                              "embed": namespace["embed_query_local"],
                              "query": client.query_points}[stage]
                    target.side_effect = error("fixture")
                    with redirect_stdout(StringIO()), self.assertRaises(error):
                        namespace["generate_one_block"]("RX-D", "RAN1#122", args)
                    driver.close.assert_called_once()
                    client.close.assert_called_once()
                    self.assertFalse(namespace["DEFAULT_OUTPUT_DIR"].exists())
                    self.assertLessEqual(client.query_points.call_count, 1)

    def test_empty_evidence_uses_observation_without_agent(self):
        namespace, _, _, _ = self.producer()
        kg = {"agreements": [], "conclusions": [], "tdoc_stats": [],
              "crs_tiered": {}, "trs": [], "total_tdoc_count": 0}
        config = {"name": "Fixture", "short_name": "Fixture"}
        calls = [
            ("synthesize_block_summary", (config, kg, {}, "RAN1#122")),
            ("synthesize_decisions", (config, kg, "RAN1#122")),
            ("synthesize_technical_detail", (config, {}, "RAN1#122")),
            ("synthesize_implementation_rec", (config, kg, "RAN1#122")),
        ]
        for name, arguments in calls:
            with self.subTest(section=name):
                self.assertIn("0건", namespace[name](*arguments))
        kg["trs"] = [{"trNumber": "38.999", "trTitle": "Fixture title"}]
        text = namespace["synthesize_tr_research"](config, kg, {})
        self.assertIn("38.999", text)
        self.assertIn("Fixture title", text)
        self.assertIn("0건", text)
        kg["conclusions"] = [{"hasConsensus": True}]
        self.assertIn("미합의 Conclusion 0건", namespace["synthesize_implementation_rec"](config, kg, "RAN1#122"))
        namespace["_llm_call"].assert_not_called()

    def test_tr_empty_fallback_uses_configured_block_name(self):
        namespace, _, _, _ = self.producer()
        vdb = SimpleNamespace(search=MagicMock(return_value=[]))
        with redirect_stdout(StringIO()):
            namespace["collect_block_vdb_data"](
                vdb, {"name": "Fixture block", "short_name": "Fixture"},
                {"vdb_queries": {}}, "RAN1#122")
        vdb.search.assert_called_once_with("ran1_tr_sections", "Fixture", limit=5)

    def test_historical_meeting_metadata_reaches_agent_context_and_appendix(self):
        namespace, _, _, _ = self.producer()
        row = {"text": "fixture", "score": 0.9,
               "metadata": {"tdocNumber": "R1-fixture", "meetingId": "RAN1#121"}}
        formatted = namespace["_format_vdb_results"]([row], "fixture", collection="ran1_tdoc_chunks")
        self.assertIn("RAN1#121", formatted)
        namespace["_llm_call"].side_effect = None
        namespace["_llm_call"].return_value = "원문 요약입니다. [VDB-TDoc:R1-fixture]"
        namespace["synthesize_technical_detail"](
            {"name": "Fixture", "short_name": "Fixture"}, {"ran1_tdoc_chunks": [row]}, "RAN1#122")
        self.assertIn("meeting=RAN1#121", namespace["_llm_call"].call_args.args[0])
        self.assertIn("meeting=RAN1#121", namespace["build_appendix_vdb"]({"ran1_tdoc_chunks": [row]}))

    def test_agent_failure_or_unretrieved_source_preserves_report_and_retry(self):
        for error in (OSError("fixture"), KeyboardInterrupt(), "출처 [VDB-TS:38.999]"):
            with self.subTest(error=error), tempfile.TemporaryDirectory() as directory:
                namespace, driver, client, _ = self.producer()
                _, args = self.fixture(namespace, directory, no_llm=False)
                namespace["_llm_call"] = namespace["actual_llm_call"]
                client.query_points.side_effect = lambda **kwargs: SimpleNamespace(points=[
                    SimpleNamespace(score=0.9, payload={"text": "fixture TS", "specNumber": "38.214"})]
                    if kwargs["collection_name"] == "ran1_ts_sections" else [])
                output = namespace["DEFAULT_OUTPUT_DIR"]
                output.mkdir()
                path = output / "RAN1122_RX_D_Fixture.md"
                path.write_bytes(b"previous report")
                expected = ValueError if isinstance(error, str) else type(error)
                with patch("approved_report_agent.report_call") as approved:
                    if isinstance(error, str):
                        approved.return_value = error
                    else:
                        approved.side_effect = error
                    with redirect_stdout(StringIO()), self.assertRaises(expected):
                        namespace["generate_one_block"]("RX-D", "RAN1#122", args)
                driver.close.assert_called_once()
                client.close.assert_called_once()
                self.assertEqual(path.read_bytes(), b"previous report")
                self.assertEqual(list(output.iterdir()), [path])
                with patch("approved_report_agent.report_call", return_value="원문 요약입니다. [VDB-TS:38.214]"):
                    with redirect_stdout(StringIO()):
                        self.assertEqual(namespace["generate_one_block"]("RX-D", "RAN1#122", args), str(path))
                self.assertIn("[VDB-TS:38.214]", path.read_text(encoding="utf-8"))

    def test_real_search_payload_requires_finite_score_and_text(self):
        for score, payload in ((True, {"text": "fixture"}), (float("inf"), {"text": "fixture"}),
                               (float("nan"), {"text": "fixture"}), ("0.9", {"text": "fixture"}),
                               (0.9, {"text": None}), (0.9, {"text": 123}), (0.9, {})):
            with self.subTest(score=score, payload=payload):
                namespace, _, client, _ = self.producer()
                client.query_points.return_value.points = [SimpleNamespace(score=score, payload=payload)]
                with redirect_stdout(StringIO()), closing(namespace["VectorDBClient"]()) as vdb:
                    with self.assertRaises(ValueError):
                        vdb.search("ran1_ts_sections", "fixture")
                client.close.assert_called_once()

    def test_count_queries_require_observed_native_nonnegative_integer(self):
        namespace, _, _, session = self.producer()
        for name in ("fetch_block_agreement_count_raw", "fetch_meeting_tdoc_count"):
            for value in (True, -1, 1.5, "1", None):
                with self.subTest(query=name, value=value):
                    session.run.return_value.single.return_value = {"cnt": value}
                    session.run.side_effect = None
                    with self.assertRaises(ValueError):
                        namespace[name](session, "fixture")
            session.run.return_value.single.return_value = None
            with self.subTest(query=name, row="absent"), self.assertRaises(ValueError):
                namespace[name](session, "fixture")
            for count in (0, 1):
                session.run.return_value.single.return_value = {"cnt": count}
                self.assertEqual(namespace[name](session, "fixture"), count)

    def test_configured_queries_are_lists_of_nonempty_strings(self):
        convert = self.producer()[0]["_vdb_queries_by_collection"]
        for value in ("fixture", None, 3, [None], [3], [" "], ["fixture", ""]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                convert({"ts_sections": value})
        self.assertEqual(convert({"ts_sections": ["fixture"]}), {"ran1_ts_sections": ["fixture"]})
        self.assertEqual(convert({"ts_sections": []}), {"ran1_ts_sections": []})

    def test_actual_main_collects_four_sources_and_uses_approved_report_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            namespace, driver, client, session = self.producer()
            self.fixture(namespace, directory)
            original_run = session.run.side_effect

            def run(query, **kwargs):
                if "count(a) AS cnt" in query or "count(t) AS cnt" in query:
                    return type(original_run(query))([{"cnt": 1}])
                if "a.resolutionId AS id" in query:
                    return [{"id": "AGR-122-1.1-001", "meeting": "RAN1#122", "content": "fixture decision",
                             "hasFFS": False, "tdocs": ["R1-fixture"], "companies": ["Fixture"]}]
                if "d.resolutionId AS id" in query:
                    return [{"id": "CON-122-1.1-001", "meeting": "RAN1#122", "content": "fixture conclusion",
                             "type": "Conclusion", "hasConsensus": False}]
                if "cr.tdocNumber AS crNumber" in query:
                    return [{"crNumber": "R1-fixture", "title": "Fixture", "meeting": "RAN1#122",
                             "meetingInt": 122, "reasonForChange": "fixture", "summaryOfChange": "fixture",
                             "workItems": [], "sections": []}]
                if "tr.trNumber AS trNumber" in query:
                    return [{"trNumber": "38.999", "trTitle": "Fixture study", "specs": []}]
                if "AS tdocCount" in query:
                    return [{"company": "Fixture", "tdocCount": 1}]
                return original_run(query, **kwargs)

            session.run.side_effect = run
            payloads = {
                "ran1_tdoc_chunks": {"content": "fixture TDoc", "tdocNumber": "R1-fixture", "meetingId": "RAN1#122"},
                "ran1_ts_sections": {"text": "fixture TS", "specNumber": "38.214", "sectionNumber": "5.2"},
                "ran1_cr_chunks": {"text": "fixture CR", "crId": "CR-fixture", "specNumber": "38.214", "sectionNumber": "5.2"},
                "ran1_tr_sections": {"text": "fixture TR", "trNumber": "38.999", "sectionNumber": "4"},
            }
            client.query_points.side_effect = lambda **kwargs: SimpleNamespace(points=[
                SimpleNamespace(score=0.9, payload=payloads[kwargs["collection_name"]])])
            namespace["_llm_call"] = namespace["actual_llm_call"]
            argv = ["block", "--meeting", "RAN1#122", "--block", "RX-D"]
            with patch.object(sys, "argv", argv), redirect_stdout(StringIO()):
                with patch("approved_report_agent.report_call", return_value="입력 근거 요약입니다.") as approved:
                    self.assertEqual(namespace["main"](), 0)
            self.assertEqual(approved.call_count, 6)
            files = list(namespace["DEFAULT_OUTPUT_DIR"].iterdir())
            self.assertEqual(len(files), 1)
            report = files[0].read_text(encoding="utf-8")
            self.assertIn("Agreement | 1건", report)
            self.assertIn("관련 TR | 1건", report)
            from validate_block_report import BlockReportParser, layer1_data_integrity
            parsed = BlockReportParser(files[0])
            self.assertEqual((parsed.block_id, parsed.meeting), ("RX-D", "RAN1#122"))
            self.assertEqual(parsed.header, {
                "agreement_count": 1, "ffs_count": 0, "conclusion_count": 1,
                "cr_count": 1, "cr_target": 1, "cr_recent": 0, "cr_history": 0,
                "tr_count": 1, "total_tdoc": 1,
                "vdb_tdoc": 1, "vdb_ts": 1, "vdb_cr": 1, "vdb_tr": 1,
            })
            self.assertFalse([finding for finding in layer1_data_integrity(parsed)
                              if finding.severity == "FAIL"])
            for collection in payloads:
                self.assertIn(collection, report)
            for tag in ("[VDB-TDoc:R1-fixture]", "[VDB-TS:38.214-5.2]",
                        "[VDB-CR:38.214-5.2]", "[VDB-TR:38.999-4]"):
                self.assertIn(tag, report)
            self.assertEqual(approved.call_args_list[0].args[0].count("Agreement 1건"), 2)
            driver.close.assert_called_once()
            client.close.assert_called_once()

    def test_unretrieved_citation_fails_instead_of_deleting_only_tag(self):
        namespace, _, _, _ = self.producer()
        validate = namespace["_validate_vdb_tags"]
        rows = [{"_source_collection": "ran1_ts_sections",
                 "metadata": {"specNumber": "38.214", "sectionNumber": "5.2"}}]
        valid = "fixture [VDB-TS:38.214-5.2]"
        self.assertEqual(validate(valid, rows, ["TS", "CR"]), valid)
        for text in ("fixture [VDB-TS:38.999]", "fixture [VDB-CR:38.214]", "fixture [VDB-Unknown:38.214]"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                validate(text, rows, ["TS", "CR"])

    def test_collection_determines_provenance_even_when_identifiers_overlap(self):
        namespace, _, _, _ = self.producer()
        format_rows, validate = namespace["_format_vdb_results"], namespace["_validate_vdb_tags"]
        for collection, metadata, tag in (
            ("ran1_cr_chunks", {"tdocNumber": "R1-fixture", "crId": "CR-fixture"}, "[VDB-CR:CR-fixture]"),
            ("ran1_tdoc_chunks", {"tdocNumber": "R1-fixture", "specNumber": "38.214"}, "[VDB-TDoc:R1-fixture]"),
            ("ran1_ts_sections", {"specNumber": "38.214", "trNumber": "38.999"}, "[VDB-TS:38.214]"),
        ):
            with self.subTest(collection=collection):
                rows = [{"text": "fixture", "score": 0.9, "metadata": metadata}]
                text = format_rows(rows, "fixture", collection=collection)
                self.assertIn(tag, text)
                self.assertEqual(validate(tag, rows, ["TS", "TDoc", "CR", "TR"]), tag)

    def test_cr_tiers_use_distinct_registered_meetings_including_empty_meetings(self):
        namespace, _, _, session = self.producer()
        meetings = ["RAN1#123", "RAN1#122b", "RAN1#122", "RAN1#121", "RAN1#120",
                    "RAN1#119", "RAN1#118", "RAN1#117", "RAN1#116"]
        registry = [{"meeting": name, "canonicalMeeting": name,
                     "meetingInt": int(re.search(r"#(\d+)", name)[1])} for name in meetings]
        # #120 has no CR and still occupies one of the five previous meeting slots.
        crs = [{"crNumber": f"R1-{i}", "meeting": row["meeting"], "meetingInt": row["meetingInt"],
                "title": "Fixture", "workItems": [], "sections": []}
               for i, row in enumerate(registry) if row["meeting"] != "RAN1#120"]
        session.run.side_effect = lambda query, **kwargs: registry if "AS canonicalMeeting" in query else crs
        fetch = namespace["fetch_block_crs"]
        result = fetch(session, "fixture", "none", "RAN1#122")
        self.assertEqual([r["meeting"] for r in result["target"]], ["RAN1#122"])
        self.assertEqual([r["meeting"] for r in result["recent"]],
                         ["RAN1#121", "RAN1#119", "RAN1#118", "RAN1#117"])
        self.assertEqual([r["meeting"] for r in result["history"]], ["RAN1#116"])
        result = fetch(session, "fixture", "none", "RAN1#122b")
        self.assertEqual([r["meeting"] for r in result["target"]], ["RAN1#122b"])
        self.assertEqual([r["meeting"] for r in result["recent"]],
                         ["RAN1#122", "RAN1#121", "RAN1#119", "RAN1#118"])
        self.assertEqual(fetch(session, "fixture", "none", "RAN1#122", context_depth=0)["recent"], [])
        for depth in (True, -1, 1.5, "5"):
            with self.subTest(depth=depth), self.assertRaises(ValueError):
                fetch(session, "fixture", "none", "RAN1#122", context_depth=depth)
        for target in ("RAN1#999", "", " "):
            with self.subTest(target=target), self.assertRaises(ValueError):
                fetch(session, "fixture", "none", target)
        for number in (True, None, -1, "122", 122.0):
            with self.subTest(number=number):
                previous = registry[2]["meetingInt"]
                registry[2]["meetingInt"] = number
                with self.assertRaises(ValueError):
                    fetch(session, "fixture", "none", "RAN1#122")
                registry[2]["meetingInt"] = previous

    def test_cr_alias_meetings_merge_by_registry_identity_and_keep_sources(self):
        namespace, _, _, session = self.producer()
        registry = [{"meeting": meeting, "canonicalMeeting": "RAN1#100", "meetingInt": 100}
                    for meeting in ("RAN1#100", "RAN1#100-e")]
        crs = [{"crNumber": "R1-fixture", "meeting": row["meeting"], "meetingInt": 100,
                "specNumber": spec, "affectsType": "AFFECTS_CORE_SPEC", "sections": ["5"]}
               for row, spec in zip(registry, ("38.211", "38.212"))]
        session.run.side_effect = lambda query, **kwargs: registry if "AS canonicalMeeting" in query else crs
        fetch = namespace["fetch_block_crs"]
        for target in ("RAN1#100", "RAN1#100-e"):
            with self.subTest(target=target):
                result = fetch(session, "fixture", "none", target)
                self.assertEqual(len(result["target"]), 1)
                cr = result["target"][0]
                self.assertEqual(cr["meeting"], "RAN1#100")
                self.assertEqual(cr["sourceMeetings"], ["RAN1#100", "RAN1#100-e"])
                self.assertEqual(cr["specNumbers"], ["38.211", "38.212"])

    def test_history_only_cr_prompt_identifies_its_actual_meeting_scope(self):
        namespace, _, _, _ = self.producer()
        agent = namespace["_llm_call"]
        agent.side_effect = None
        agent.return_value = "과거 CR 분석입니다."
        cr = {"crNumber": "R1-fixture", "meeting": "RAN1#100", "specNumber": "38.fixture"}
        cfg = {"short_name": "Fixture", "name": "Fixture"}
        namespace["synthesize_cr_impact"](cfg, {"crs_tiered": {
            "target": [], "recent": [], "history": [cr]}}, {})
        prompt = agent.call_args.args[0]
        self.assertIn("이번 미팅과 최근 미팅 CR 조회는 각각 0건", prompt)
        self.assertIn("RAN1#100", prompt)
        self.assertNotIn("최근 미팅 CR을 주 분석 대상으로", prompt)

    def test_real_front_end_config_uses_literal_primary_keywords(self):
        namespace, _, _, _ = self.producer()
        root = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
        config = json.loads((root / "ontology/config/block_keyword_mapping.json").read_text())
        cfg = config["blocks"]["RX-A"]
        for text in ("The receiver front-end shall be assessed.",
                     "The receiver front end shall be assessed."):
            with self.subTest(text=text):
                self.assertIsNotNone(re.fullmatch(cfg["neo4j_regex"], text))
                rows = [{"content": text}]
                self.assertEqual(namespace["filter_by_primary_keywords"](rows, cfg["primary_keywords"]), rows)

    def test_cr_merge_preserves_distinct_meetings_and_checks_identity_conflicts(self):
        namespace, _, _, _ = self.producer()
        merge = namespace["_merge_cr_rows"]
        base = {"crNumber": "R1-fixture", "meeting": "RAN1#122", "meetingInt": 122,
                "title": "Fixture", "specNumber": None, "affectsType": None,
                "sections": [], "workItems": [], "crPackId": None}
        rows = merge([base, dict(base), {**base, "meeting": "RAN1#121", "meetingInt": 121}])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["impacts"], [])
        self.assertEqual(rows[0]["crPackIds"], [])
        for change in ({"crNumber": None}, {"meeting": ""}, {"title": "contradiction"},
                       {"sections": "5"}, {"sections": False}, {"workItems": False},
                       {"workItems": [7]}, {"crPackId": 3},
                       {"specNumber": "38.211"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                merge([base, {**base, **change}])
        self.assertEqual(base["sections"], [])

    def test_cr_meeting_number_type_is_checked_before_merging_in_both_orders(self):
        namespace, _, _, session = self.producer()
        valid = {"crNumber": "R1-fixture", "meeting": "RAN1#122", "meetingInt": 122}
        registry = [{"meeting": "RAN1#122", "canonicalMeeting": "RAN1#122", "meetingInt": 122}]
        fetch = namespace["fetch_block_crs"]
        for number in (True, 122.0, -1, "122"):
            for reverse in (False, True):
                with self.subTest(number=number, reverse=reverse):
                    rows = [valid, {**valid, "meetingInt": number}][::(-1 if reverse else 1)]
                    session.run.side_effect = lambda query, **kwargs: registry if "AS canonicalMeeting" in query else rows
                    with self.assertRaises(ValueError):
                        fetch(session, "fixture", "none", "RAN1#122")
                    with self.assertRaises(ValueError):
                        fetch(session, "fixture", "none")
        session.run.side_effect = lambda query, **kwargs: [{**valid, "meetingInt": None}]
        self.assertEqual(fetch(session, "fixture", "none")["target"][0]["meetingInt"], None)

    def test_one_cr_keeps_all_spec_impacts_without_inflating_meeting_count(self):
        namespace, _, _, session = self.producer()
        base = {"crNumber": "R1-fixture", "title": "Fixture", "meeting": "RAN1#122",
                "meetingInt": 122, "reasonForChange": "fixture", "release": "Rel-20"}
        rows = [
            {**base, "specNumber": "38.211", "affectsType": "AFFECTS_CORE_SPEC", "sections": ["5"],
             "workItems": ["WI-one"], "crPackId": "pack-one"},
            {**base, "specNumber": "38.212", "affectsType": "AFFECTS_TEST_SPEC", "sections": ["6"],
             "workItems": ["WI-two"], "crPackId": "pack-two"},
            {**base, "specNumber": "38.211", "affectsType": "AFFECTS_CORE_SPEC", "sections": ["7"],
             "workItems": ["WI-one"], "crPackId": "pack-one"},
        ]
        session.run.side_effect = lambda query, **kwargs: ([
            {"meeting": "RAN1#122", "canonicalMeeting": "RAN1#122", "meetingInt": 122}]
            if "AS canonicalMeeting" in query else rows)
        result = namespace["fetch_block_crs"](session, "fixture", "none", "RAN1#122")
        self.assertEqual(len(result["target"]), 1)
        cr = result["target"][0]
        self.assertEqual(cr["specNumbers"], ["38.211", "38.212"])
        self.assertEqual(cr["crPackIds"], ["pack-one", "pack-two"])
        self.assertEqual(cr["workItem"], "WI-one, WI-two")
        self.assertEqual(cr["impacts"], [
            {"specNumber": "38.211", "affectsType": "AFFECTS_CORE_SPEC", "sections": ["5", "7"]},
            {"specNumber": "38.212", "affectsType": "AFFECTS_TEST_SPEC", "sections": ["6"]},
        ])
        rendered, count = namespace["_build_tiered_cr_text"](result)
        self.assertEqual(count, 1)
        self.assertIn("38.211", rendered)
        self.assertIn("38.212", rendered)
        self.assertIn("AFFECTS_CORE_SPEC", rendered)
        self.assertIn("AFFECTS_TEST_SPEC", rendered)
        self.assertEqual(rows[0]["workItems"], ["WI-one"])

    def test_publish_fault_preserves_prior_report_removes_temp_and_retry(self):
        import common.atomic_io as atomic_io
        for stage in ("fsync", "replace"):
            for error in (OSError, KeyboardInterrupt):
                with self.subTest(stage=stage, error=error), tempfile.TemporaryDirectory() as directory:
                    namespace, _, _, _ = self.producer()
                    _, args = self.fixture(namespace, directory, no_vectordb=True)
                    output = namespace["DEFAULT_OUTPUT_DIR"]
                    output.mkdir()
                    path = output / "RAN1122_RX_D_Fixture.md"
                    path.write_bytes(b"previous report")
                    with patch.object(atomic_io.os, stage, side_effect=error("fixture")):
                        with redirect_stdout(StringIO()), self.assertRaises(error):
                            namespace["generate_one_block"]("RX-D", "RAN1#122", args)
                    self.assertEqual(path.read_bytes(), b"previous report")
                    self.assertEqual(list(output.iterdir()), [path])
                    with redirect_stdout(StringIO()):
                        self.assertEqual(namespace["generate_one_block"]("RX-D", "RAN1#122", args), str(path))
                    self.assertIn("# RAN1#122", path.read_text(encoding="utf-8"))

    def test_cli_scope_is_exclusive_and_empty_chain_is_failure(self):
        for argv in (["--block", "RX-D", "--all"], ["--all", "--chain", "RX"], []):
            namespace, _, _, _ = self.producer()
            with patch.object(sys, "argv", ["block", "--meeting", "RAN1#122", *argv]):
                with redirect_stdout(StringIO()), patch("sys.stderr", new=StringIO()):
                    with self.assertRaises(SystemExit) as result:
                        namespace["main"]()
            self.assertEqual(result.exception.code, 2)
        with tempfile.TemporaryDirectory() as directory:
            namespace, _, _, _ = self.producer()
            self.fixture(namespace, directory)
            namespace["generate_one_block"] = MagicMock()
            with patch.object(sys, "argv", ["block", "--meeting", "RAN1#122", "--chain", "TX"]):
                with redirect_stdout(StringIO()):
                    self.assertEqual(namespace["main"](), 1)
            namespace["generate_one_block"].assert_not_called()


class CSIReportSourceTests(unittest.TestCase):
    @staticmethod
    def actual_runtime(folder):
        """실제 CSI 클래스·수집기·main을 읽고 외부 전송 계층만 합성으로 바꾼다."""
        path = Path(__file__).with_name("generate_csi_port_report.py")
        constants = {"VDB_QUERIES", "TS_CSI_QUERIES", "CR_QUERIES", "TR_QUERIES",
                     "CSI_PORT_REGEX", "_AGR_NOISE_REGEX", "_SECTION_TITLE_KEYWORDS",
                     "_SPEC_TAG_BY_COLLECTION", "_VDB_LABEL_MAP", "_NEG_DIR_RE", "_POS_DIR_RE"}
        definitions = [node for node in ast.parse(path.read_text(encoding="utf-8")).body
                       if isinstance(node, (ast.FunctionDef, ast.ClassDef)) or
                       isinstance(node, ast.Assign) and any(
                           isinstance(target, ast.Name) and
                           (target.id.startswith("VDB_KEY_") or target.id in constants)
                           for target in node.targets)]

        class FixedDatetime:
            @staticmethod
            def now():
                return datetime(2000, 1, 1)

        from common.atomic_io import write_text_atomic
        driver, client, parser = MagicMock(), MagicMock(), MagicMock()
        session = driver.session.return_value.__enter__.return_value
        session.execute_read.return_value = []
        client.query_points.return_value = SimpleNamespace(points=[])
        parser.parse_args.return_value = SimpleNamespace(
            output_dir=folder, no_llm=True, no_vectordb=False)
        namespace = dict(re=re, Path=Path, datetime=FixedDatetime, time=time,
                         defaultdict=defaultdict, closing=closing,
                         argparse=SimpleNamespace(ArgumentParser=lambda **kwargs: parser),
                         GraphDatabase=SimpleNamespace(driver=MagicMock(return_value=driver)),
                         NEO4J_URI="bolt://fixture.invalid", NEO4J_AUTH=("fixture", "fixture"),
                         QdrantClient=MagicMock(return_value=client),
                         Filter=SimpleNamespace, FieldCondition=SimpleNamespace, MatchValue=SimpleNamespace,
                         embed_query_local=MagicMock(return_value=[1.0, 0.0]),
                         strip_math_markup=strip_math_markup, write_text_atomic=write_text_atomic)
        exec(compile(ast.Module(body=definitions, type_ignores=[]), str(path), "exec"), namespace)
        namespace["_llm_call"] = MagicMock(side_effect=AssertionError("no-llm must skip model calls"))
        return namespace, driver, client, parser.parse_args.return_value

    def test_actual_vector_connection_failures_propagate_and_close_owned_client(self):
        for fault in (OSError("synthetic connection failure"), KeyboardInterrupt()):
            with self.subTest(fault=type(fault).__name__):
                namespace, _, client, _ = self.actual_runtime("unused-fixture")
                client.get_collections.side_effect = fault
                with redirect_stdout(StringIO()), self.assertRaises(type(fault)) as caught:
                    namespace["VectorDBClient"]()
                self.assertIs(caught.exception, fault)
                client.close.assert_called_once()
                namespace["embed_query_local"].assert_not_called()
                client.query_points.assert_not_called()

    def test_actual_search_distinguishes_empty_result_failures_and_invalid_target(self):
        namespace, _, client, _ = self.actual_runtime("unused-fixture")
        with redirect_stdout(StringIO()):
            vdb = namespace["VectorDBClient"]()
        self.assertEqual(vdb.search("ran1_ts_sections", "fixture", filters={"specNumber": "38.fixture"}), [])
        query = client.query_points.call_args.kwargs
        self.assertEqual((query["query_filter"].must[0].key,
                          query["query_filter"].must[0].match.value), ("specNumber", "38.fixture"))
        for stage in ("embedding", "query"):
            for fault in (OSError("synthetic " + stage + " failure"), KeyboardInterrupt()):
                with self.subTest(stage=stage, fault=type(fault).__name__):
                    namespace["embed_query_local"].side_effect = fault if stage == "embedding" else None
                    client.query_points.side_effect = fault if stage == "query" else None
                    client.query_points.reset_mock()
                    with self.assertRaises(type(fault)) as caught:
                        vdb.search("ran1_ts_sections", "fixture")
                    self.assertIs(caught.exception, fault)
                    if stage == "embedding":
                        client.query_points.assert_not_called()
        namespace["embed_query_local"].side_effect = None
        client.query_points.side_effect = None
        client.query_points.reset_mock()
        with self.assertRaises(ValueError):
            vdb.search("unknown_collection", "fixture")
        vdb.available = False
        with self.assertRaises(RuntimeError):
            vdb.search("ran1_ts_sections", "fixture")
        client.query_points.assert_not_called()

    def test_actual_main_preserves_prior_report_on_vdb_failure_and_retries(self):
        with tempfile.TemporaryDirectory(prefix="spectra-csi-failure-unit-") as folder:
            namespace, driver, client, args = self.actual_runtime(folder)
            with redirect_stdout(StringIO()):
                output = Path(namespace["main"]())
            previous = output.read_bytes()
            self.assertIn("VectorDB 검색 결과 0건", output.read_text(encoding="utf-8"))
            for stage in ("connection", "embedding", "query"):
                for fault in (OSError("synthetic " + stage + " failure"), KeyboardInterrupt()):
                    with self.subTest(stage=stage, fault=type(fault).__name__):
                        client.get_collections.side_effect = fault if stage == "connection" else None
                        namespace["embed_query_local"].side_effect = fault if stage == "embedding" else None
                        client.query_points.side_effect = fault if stage == "query" else None
                        driver.close.reset_mock()
                        client.close.reset_mock()
                        with redirect_stdout(StringIO()), self.assertRaises(type(fault)) as caught:
                            namespace["main"]()
                        self.assertIs(caught.exception, fault)
                        self.assertEqual(output.read_bytes(), previous)
                        self.assertEqual(list(Path(folder).iterdir()), [output])
                        driver.close.assert_called_once()
                        client.close.assert_called_once()
                        client.get_collections.side_effect = None
                        namespace["embed_query_local"].side_effect = None
                        client.query_points.side_effect = None
                        with redirect_stdout(StringIO()):
                            self.assertEqual(Path(namespace["main"]()), output)
                        self.assertEqual(output.read_bytes(), previous)

            def successful_query(**kwargs):
                points = [SimpleNamespace(score=0.9, payload={"specNumber": "38.fixture",
                    "sectionNumber": "1", "text": "Synthetic section"})]
                return SimpleNamespace(points=points if kwargs["collection_name"] == "ran1_ts_sections" else [])

            client.query_points.side_effect = successful_query
            with redirect_stdout(StringIO()):
                namespace["main"]()
            report = output.read_text(encoding="utf-8")
            source = next(line for line in report.splitlines() if "**데이터 소스**" in line)
            self.assertIn("ran1_ts_sections", source)
            self.assertNotIn("0건", source)
            self.assertIn("Synthetic section", report)

            # 명시적 생략에서는 실제로 연결·모델·검색을 호출하지 않는다.
            args.no_vectordb = True
            namespace["QdrantClient"].reset_mock()
            namespace["embed_query_local"].reset_mock()
            client.query_points.reset_mock()
            with redirect_stdout(StringIO()):
                namespace["main"]()
            self.assertIn("VectorDB 검색 건너뜀", output.read_text(encoding="utf-8"))
            namespace["QdrantClient"].assert_not_called()
            namespace["embed_query_local"].assert_not_called()
            client.query_points.assert_not_called()
            namespace["_llm_call"].assert_not_called()

    def test_no_llm_main_reports_actual_sources_and_preserves_report_on_write_failure(self):
        path = Path(__file__).with_name("generate_csi_port_report.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {"main", "build_appendix_a", "build_appendix_b", "build_appendix_g",
                 "build_appendix_vdb", "_strip_latex", "_detect_direction",
                 "compute_confidence_level", "_format_vdb_results"}
        definitions = []
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in names:
                definitions.append(node)
            elif isinstance(node, ast.Assign) and any(
                    isinstance(t, ast.Name) and (t.id.startswith("VDB_KEY_") or t.id in {
                        "_VDB_LABEL_MAP", "_SPEC_TAG_BY_COLLECTION", "_NEG_DIR_RE", "_POS_DIR_RE"})
                    for t in node.targets):
                definitions.append(node)
        class FixedDatetime:
            @staticmethod
            def now():
                return datetime(2000, 1, 1)
        with patch.object(sys, "path", [str(path.resolve().parents[3] / "common"), *sys.path]):
            from common import atomic_io
        for mode in ("skipped", "empty", "hit"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix="spectra-csi-review-") as folder:
                driver, client, parser = MagicMock(), MagicMock(), MagicMock()
                parser.parse_args.return_value = SimpleNamespace(
                    output_dir=folder, no_llm=True, no_vectordb=mode == "skipped")
                session = driver.session.return_value.__enter__.return_value
                session.execute_read.return_value = []
                vectors = {"ran1_ts_sections": [{"metadata": {"specNumber": "38.fixture",
                    "sectionNumber": "1"}, "text": "Synthetic section", "score": 0.9}]} if mode == "hit" else {}
                namespace = {"re": re, "Path": Path, "datetime": FixedDatetime,
                    "strip_math_markup": strip_math_markup,
                    "closing": closing, "argparse": SimpleNamespace(ArgumentParser=lambda **kwargs: parser),
                    "get_driver": lambda: driver,
                    "VectorDBClient": lambda: SimpleNamespace(available=True, client=client),
                    "collect_vdb_data": lambda vdb: vectors,
                    "write_text_atomic": atomic_io.write_text_atomic,
                    "_llm_call": MagicMock(side_effect=AssertionError("no-llm must skip model calls"))}
                main = next(n for n in definitions if isinstance(n, ast.FunctionDef) and n.name == "main")
                namespace.update({n.id: n.id for n in ast.walk(main)
                                  if isinstance(n, ast.Name) and n.id.startswith("fetch_")})
                exec(compile(ast.Module(body=definitions, type_ignores=[]), str(path), "exec"), namespace)
                with redirect_stdout(StringIO()):
                    output = Path(namespace["main"]())
                text = output.read_text(encoding="utf-8")
                source = next(line for line in text.splitlines() if "**데이터 소스**" in line)
                if mode == "hit":
                    self.assertIn("ran1_ts_sections", source)
                else:
                    self.assertIn("VectorDB 검색 건너뜀" if mode == "skipped" else "VectorDB 검색 결과 0건", source)
                self.assertNotIn("4개 컬렉션", source)
                self.assertIn("(--no-llm 모드)", text)
                namespace["_llm_call"].assert_not_called()
                old = output.read_bytes()
                for operation in ("fsync", "replace"):
                    for failure in (OSError("synthetic write failure"), KeyboardInterrupt()):
                        with self.subTest(operation=operation, failure=type(failure).__name__), \
                                patch.object(atomic_io.os, operation, side_effect=failure), \
                                redirect_stdout(StringIO()), self.assertRaises(type(failure)):
                            namespace["main"]()
                        self.assertEqual(output.read_bytes(), old)
                        self.assertEqual(list(Path(folder).iterdir()), [output])
                with redirect_stdout(StringIO()):
                    self.assertEqual(Path(namespace["main"]()), output)
                self.assertEqual(output.read_bytes(), old)
                self.assertEqual(driver.close.call_count, 6)
                self.assertEqual(client.close.call_count, 0 if mode == "skipped" else 6)

    @staticmethod
    def helpers():
        path = Path(__file__).with_name("generate_csi_port_report.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        functions = [node for node in tree.body if
                     (isinstance(node, ast.FunctionDef) and node.name in {
                         "compute_recency_tier", "build_appendix_b", "_detect_direction"}) or
                     (isinstance(node, ast.Assign) and any(isinstance(target, ast.Name)
                      and target.id in {"_POS_DIR_RE", "_NEG_DIR_RE"} for target in node.targets))]
        namespace = {"re": re}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), namespace)
        return namespace

    def test_unknown_meeting_order_is_not_promoted_to_recent(self):
        recency = self.helpers()["compute_recency_tier"]
        for population in ([], [122], [122, 121]):
            with self.subTest(population=population):
                self.assertEqual(recency(0, population), ("unknown", "❓미상"))
        ranked = list(range(110, 123))
        self.assertEqual(recency(122, ranked)[0], "T1")
        self.assertEqual(recency(119, ranked)[0], "T2")
        self.assertEqual(recency(114, ranked)[0], "T3")

    def test_absent_release_describes_observation_without_inventing_cause(self):
        text = self.helpers()["build_appendix_b"]([
            {"crNumber": "R1-1", "release": None, "sections": [], "specNumber": "38.214"}])
        self.assertIn("조회된 CR 메타데이터", text)
        self.assertNotIn("포털", text)
        self.assertNotIn("Cover Sheet", text)

    def test_direction_requires_whole_positive_verbs(self):
        detect = self.helpers()["_detect_direction"]
        for text in ("unsupported feature", "disagreement remains", "unconfirmed proposal"):
            with self.subTest(text=text):
                self.assertEqual(detect(text), "미정")
        self.assertEqual(detect("RAN1 agreed to support this feature"), "지원")
        self.assertEqual(detect("RAN1 does not support this feature"), "미지원/미합의")

    def test_prompts_preserve_evidence_scope_for_empty_and_historical_ffs_inputs(self):
        path = Path(__file__).with_name("generate_csi_port_report.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {"compute_recency_tier", "compute_confidence_level", "format_item_with_labels",
                 "build_confidence_matrix", "_summarize_content_for_matrix", "_format_vdb_results",
                 "_validate_vdb_tags", "_clean_empty_latex", "_strip_leading_heading"}
        names.update(n.name for n in tree.body if isinstance(n, ast.FunctionDef)
                     and n.name.startswith("synthesize_"))
        prompts = []
        namespace = {"re": re, "defaultdict": defaultdict,
                     "_SECTION_TITLE_KEYWORDS": [],
                     "_llm_call": lambda prompt, **kwargs: prompts.append(prompt) or "fixture"}
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id.startswith("VDB_KEY_"):
                        namespace[target.id] = ast.literal_eval(node.value)
        definitions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        exec(compile(ast.Module(body=definitions, type_ignores=[]), str(path), "exec"), namespace)
        base = {key: [] for key in ("agreements", "conclusions", "crs", "trs", "meeting_trend")}
        for records in ([], [{"id": "AGR-fixture", "meeting": "RAN1#100",
                              "meetingInt": 100, "content": "Fixture FFS", "hasFFS": True}]):
            with self.subTest(historical_ffs=len(records)):
                data = {**base, "agreements": records}
                namespace["synthesize_one_page_executive"](data, {})
                namespace["synthesize_implications"](data, {})
                namespace["synthesize_decisions"](data)
                namespace["synthesize_implementation_roadmap"](data)
        for prompt in prompts:
            for unsupported in ("최신일수록 신뢰도 높음", "가장 신뢰도 높음",
                                "즉시 구현 가능", "구현 착수가 가능합니다",
                                "모든 게이트가 ✅인 경우는 FFS=0"):
                self.assertNotIn(unsupported, prompt)
        self.assertTrue(any("현재 해소 여부" in p and "[확인 필요]" in p for p in prompts))

    def test_failed_kg_query_closes_driver_before_propagating(self):
        path = Path(__file__).with_name("generate_csi_port_report.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
        driver = MagicMock()
        driver.session.return_value.__enter__.return_value.execute_read.side_effect = RuntimeError("fixture query")
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            parser = MagicMock()
            parser.parse_args.return_value = SimpleNamespace(
                output_dir=folder, no_llm=True, no_vectordb=True)
            namespace = {"argparse": SimpleNamespace(ArgumentParser=lambda **kwargs: parser),
                         "Path": Path, "datetime": datetime, "closing": closing,
                         "get_driver": lambda: driver, "fetch_csi_agreements": object()}
            exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
            with redirect_stdout(StringIO()), self.assertRaisesRegex(RuntimeError, "fixture query"):
                namespace["main"]()
            driver.close.assert_called_once()
            self.assertEqual(list(Path(folder).iterdir()), [])


class PremeetingFallbackTests(unittest.TestCase):
    @staticmethod
    def actual_runtime(folder):
        """실제 client·수집기·main에서 전송 계층과 KG 입력만 합성으로 제공합니다."""
        path = Path(__file__).with_name("generate_premeeting_review.py")
        names = {"VectorDBClient", "main", "run_vdb_searches", "_get_vdb_query",
                 "_filter_vdb_noise", "_dedup_cross_domain"}
        definitions = [node for node in ast.parse(path.read_text(encoding="utf-8")).body
                       if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names]

        class FixedDatetime:
            @staticmethod
            def now():
                return datetime(2000, 1, 1)

        client, parser = MagicMock(), MagicMock()
        client.query_points.return_value = SimpleNamespace(points=[])
        factory = MagicMock(return_value=client)
        parser.parse_args.return_value = SimpleNamespace(
            meeting="RAN1#fixture", no_llm=True, no_vectordb=False,
            focus_company="Fixture Co", output_dir=str(folder))
        data = {"tdocs": [{"agendaNumber": "1", "title": "Synthetic topic"}],
                "priorAgreements": [], "openFFS": []}
        namespace = dict(re=re, defaultdict=defaultdict, Path=Path, time=time, sys=sys,
                         datetime=FixedDatetime, DEFAULT_OUTPUT_DIR=Path(folder),
                         argparse=SimpleNamespace(ArgumentParser=lambda **kwargs: parser),
                         extract_all_neo4j=MagicMock(return_value=data),
                         embed_query_local=MagicMock(return_value=[1.0, 0.0]),
                         classify_agenda_item=lambda agenda: "Synthetic domain",
                         _DOMAIN_TO_VDB_KEYWORDS={},
                         detect_conflicts=MagicMock(return_value=[]),
                         build_report=MagicMock(return_value="Synthetic report"),
                         _llm_call=MagicMock(side_effect=AssertionError("no-llm must skip models")))
        exec(compile(ast.Module(body=definitions, type_ignores=[]), str(path), "exec"), namespace)
        for name in ("synthesize_executive_summary", "synthesize_conflict_analysis", "synthesize_recommendations"):
            namespace[name] = MagicMock(side_effect=AssertionError("no-llm must skip models"))
        modules = {"qdrant_client": SimpleNamespace(QdrantClient=factory),
                   "qdrant_client.models": SimpleNamespace(Filter=SimpleNamespace,
                        FieldCondition=SimpleNamespace, MatchValue=SimpleNamespace, Range=SimpleNamespace)}
        return namespace, client, factory, parser.parse_args.return_value, modules

    def test_actual_vdb_client_distinguishes_empty_results_from_failures_and_closes(self):
        namespace, client, factory, _, modules = self.actual_runtime("unused-fixture")
        for fault in (OSError("private credential"), KeyboardInterrupt()):
            with self.subTest(stage="connection", fault=type(fault).__name__):
                client.get_collections.side_effect = fault
                client.close.reset_mock()
                output = StringIO()
                with patch.dict(sys.modules, modules), redirect_stdout(output), self.assertRaises(type(fault)) as raised:
                    namespace["VectorDBClient"]()
                self.assertIs(raised.exception, fault)
                client.close.assert_called_once()
                self.assertNotIn("private credential", output.getvalue())
        client.get_collections.side_effect = None
        client.close.reset_mock()
        with patch.dict(sys.modules, modules):
            vdb = namespace["VectorDBClient"]()
            self.assertEqual(vdb.search("ran1_ts_sections", "fixture", filters={"specNumber": "38.fixture"}), [])
            filters = client.query_points.call_args.kwargs["query_filter"]
            self.assertEqual((filters.must[0].key, filters.must[0].match.value), ("specNumber", "38.fixture"))
            for stage in ("embedding", "query"):
                for fault in (OSError("private credential"), KeyboardInterrupt()):
                    with self.subTest(stage=stage, fault=type(fault).__name__):
                        namespace["embed_query_local"].side_effect = fault if stage == "embedding" else None
                        client.query_points.side_effect = fault if stage == "query" else None
                        client.query_points.reset_mock()
                        output = StringIO()
                        with redirect_stdout(output), self.assertRaises(type(fault)) as raised:
                            vdb.search("ran1_ts_sections", "fixture")
                        self.assertIs(raised.exception, fault)
                        self.assertNotIn("private credential", output.getvalue())
                        if stage == "embedding":
                            client.query_points.assert_not_called()
            namespace["embed_query_local"].side_effect = None
            client.query_points.side_effect = None
            client.query_points.reset_mock()
            with self.assertRaises(ValueError):
                vdb.search("unknown", "fixture")
            vdb.close()
            vdb.close()
            with self.assertRaises(RuntimeError):
                vdb.search("ran1_ts_sections", "fixture")
            client.query_points.assert_not_called()
            client.close.assert_called_once()

    def test_actual_main_vdb_failures_preserve_reports_before_scoring_or_writing(self):
        for existing in (False, True):
            for stage in ("connection", "embedding", "query"):
                for fault in (OSError("private credential"), KeyboardInterrupt()):
                    with self.subTest(existing=existing, stage=stage, fault=type(fault).__name__), tempfile.TemporaryDirectory() as temp:
                        folder = Path(temp) / "reports"
                        previous = folder / "premeeting_review_RAN1fixture_20000101_0000.md"
                        if existing:
                            folder.mkdir()
                            previous.write_text("Existing report")
                        namespace, client, _, _, modules = self.actual_runtime(folder)
                        client.get_collections.side_effect = fault if stage == "connection" else None
                        namespace["embed_query_local"].side_effect = fault if stage == "embedding" else None
                        client.query_points.side_effect = fault if stage == "query" else None
                        output = StringIO()
                        with patch.dict(sys.modules, modules), redirect_stdout(output), self.assertRaises(type(fault)) as raised:
                            namespace["main"]()
                        self.assertIs(raised.exception, fault)
                        namespace["detect_conflicts"].assert_not_called()
                        namespace["build_report"].assert_not_called()
                        namespace["_llm_call"].assert_not_called()
                        self.assertNotIn("private credential", output.getvalue())
                        client.close.assert_called_once()
                        if existing:
                            self.assertEqual(previous.read_text(), "Existing report")
                            self.assertEqual(list(folder.iterdir()), [previous])
                        else:
                            self.assertFalse(folder.exists())

    def test_actual_main_explicit_no_vdb_skips_model_and_normal_empty_queries_finish(self):
        for skipped in (False, True):
            with self.subTest(skipped=skipped), tempfile.TemporaryDirectory() as temp:
                folder = Path(temp) / "reports"
                namespace, client, factory, args, modules = self.actual_runtime(folder)
                args.no_vectordb = skipped
                with patch.dict(sys.modules, modules), redirect_stdout(StringIO()):
                    namespace["main"]()
                namespace["detect_conflicts"].assert_called_once()
                vectors = namespace["detect_conflicts"].call_args.args[1]
                self.assertEqual(vectors, {"ran1_ts_sections": {}, "ran1_cr_chunks": {},
                                          "ran1_tr_sections": {}, "tdoc_content": {}})
                self.assertEqual(len(list(folder.iterdir())), 1)
                namespace["_llm_call"].assert_not_called()
                if skipped:
                    factory.assert_not_called()
                    namespace["embed_query_local"].assert_not_called()
                    client.query_points.assert_not_called()
                else:
                    self.assertEqual(client.query_points.call_count, 3)
                    self.assertEqual(namespace["embed_query_local"].call_count, 3)
                    client.close.assert_called_once()

    @staticmethod
    def renderer():
        path = Path(__file__).with_name("generate_premeeting_review.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {"build_report", "_compute_risk_score", "_classify_tdoc_priority", "_is_focus_company"}
        functions = [n for n in tree.body
                     if isinstance(n, ast.FunctionDef) and n.name in names]
        namespace = {
            "defaultdict": defaultdict, "datetime": datetime, "re": re,
            "classify_agenda_item": lambda agenda: "fixture domain",
            "latex_to_readable": lambda text: text,
            "_HARDCODED_ACRONYMS": {},
            "_collect_used_acronyms": lambda text, dictionary: [],
            "_fix_llm_heading_level": lambda text: text,
            "_remove_meta_statements": lambda text: text,
            "_fix_conflict_grade": lambda text: text,
        }
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), namespace)
        return namespace

    @staticmethod
    def inputs(namespace, scoring):
        agr_count, ffs_count, recent_count, tdoc_count, _, _ = scoring
        level, score = namespace["_compute_risk_score"](*scoring)
        tdoc = {"tdocNumber": "R1-1234567", "company": "Fixture Co",
                "title": "Fixture proposal", "status": "submitted", "agendaNumber": "10.2"}
        agreement = {"resolutionId": "AGR-122-10.2-001", "meetingNumber": "RAN1#122",
                     "content": "Fixture reference text"}
        tdocs = [{**tdoc, "tdocNumber": f"R1-{1234567 + i}"} for i in range(tdoc_count)]
        agreements = [{**agreement, "resolutionId": f"AGR-122-10.2-{i + 1:03d}"}
                      for i in range(agr_count)]
        conflict = {"domain": "fixture domain", "risk_level": level, "risk_score": score,
                    "tdoc_count": tdoc_count, "tdocs": tdocs,
                    "prior_agreement_count": agr_count,
                    "prior_agreements": agreements,
                    "open_ffs_count": ffs_count, "open_ffs": agreements[:ffs_count],
                    "recency_buckets": {"recent": agreements[:recent_count],
                                        "mid": agreements[recent_count:], "old": []}}
        data = {"info": {"meetingNumber": "RAN1#123", "workingGroup": "RAN1"},
                "tdocs": conflict["tdocs"], "companyBreakdown": [], "agendaResolutions": [],
                "sectionCrHistory": [], "hotSections": []}
        return data, conflict

    def test_data_draft_preserves_computed_risk_and_candidate_evidence(self):
        namespace = self.renderer()
        cases = {"HIGH": (30, 5, 30, 20, False, 10),
                 "MEDIUM": (15, 2, 8, 10, False, 3),
                 "LOW": (1, 0, 0, 1, False, 0)}
        for expected, scoring in cases.items():
            with self.subTest(level=expected):
                data, conflict = self.inputs(namespace, scoring)
                self.assertEqual(conflict["risk_level"], expected)
                report = namespace["build_report"](data, [conflict], {}, "", {}, "", None)
                section = report.split("## 3. 충돌 사전 분석", 1)[1].split("## 4. Spec 영향 분석", 1)[0]
                self.assertNotIn("직접적 충돌 리스크는 낮은 편", section)
                self.assertIn(f"{expected} ({conflict['risk_score']:.2f})입니다", section)
                self.assertIn(f"기존 {scoring[0]}건의 Agreement", section)
                self.assertIn("R1-1234567", section)
                self.assertIn("AGR-122-10.2-001", section)
                self.assertIn("Fixture reference text", section)

    def test_supplied_analysis_and_empty_candidate_controls(self):
        namespace = self.renderer()
        data, conflict = self.inputs(namespace, (30, 5, 30, 20, False, 10))
        report = namespace["build_report"](
            data, [conflict], {}, "", {"fixture domain": "Fixture supplied analysis"}, "", None)
        section = report.split("## 3. 충돌 사전 분석", 1)[1].split("## 4. Spec 영향 분석", 1)[0]
        self.assertIn("Fixture supplied analysis", section)
        self.assertNotIn("관련 TDoc과 기존 Agreement 후보를 아래에 제시합니다", section)
        empty = namespace["build_report"](data, [], {}, "", {}, "", None)
        self.assertIn("충돌 후보가 감지되지 않았습니다", empty)

    def test_historical_ffs_and_heuristic_score_keep_their_actual_scope(self):
        namespace = self.renderer()
        data, conflict = self.inputs(namespace, (30, 5, 30, 20, False, 10))
        report = namespace["build_report"](data, [conflict], {}, "", {}, "", None)
        self.assertIn("과거 FFS 기록 5건", report)
        self.assertIn("현재 해소 여부는 후속 결정과 대조", report)
        self.assertIn("스코어는 검토 우선순위", report)
        self.assertNotIn("미해결 FFS", report)

    def test_shared_matching_preserves_exact_fuzzy_and_threshold_behavior(self):
        namespace = self.renderer()
        path = Path(__file__).with_name("generate_premeeting_review.py")
        function = next(n for n in ast.parse(path.read_text()).body
                        if isinstance(n, ast.FunctionDef) and n.name == "detect_conflicts")
        target = "AI: alpha beta gamma delta"
        namespace.update({"CATCH_ALL_DOMAIN": "other", "_classify_by_content": lambda text: None,
                          "_classify_agreement_domain": lambda row: row["domain"],
                          "classify_agenda_item": lambda agenda: target,
                          "_bucket_agreements_by_recency": lambda rows, target: {
                              "recent": rows, "mid": [], "old": []}})
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
        tdoc = {"title": "Fixture", "company": "Acme", "agendaNumber": "1"}
        cases = (([target, "AI: alpha beta gamma delta epsilon"], 1),
                 (["AI: alpha beta gamma delta epsilon"], 1),
                 (["AI: alpha beta gamma zeta"], 0))
        for domains, expected in cases:
            with self.subTest(domains=domains):
                rows = [{"domain": domain} for domain in domains]
                data = {"info": {"meetingNumberInt": 123}, "tdocs": [tdoc],
                        "priorAgreements": rows, "openFFS": rows}
                conflicts = namespace["detect_conflicts"](data, {}, "Acme")
                if expected:
                    self.assertEqual(len(conflicts), 1)
                    self.assertEqual(conflicts[0]["prior_agreement_count"], expected)
                    self.assertEqual(conflicts[0]["open_ffs_count"], expected)
                else:
                    self.assertEqual(conflicts, [])

    def test_kg_driver_closes_on_missing_meeting_normal_result_and_failure(self):
        path = Path(__file__).with_name("generate_premeeting_review.py")
        function = next(n for n in ast.parse(path.read_text()).body
                        if isinstance(n, ast.FunctionDef) and n.name == "extract_all_neo4j")
        queries = {n.id for n in ast.walk(function)
                   if isinstance(n, ast.Name) and n.id.startswith("fetch_")}
        for mode in ("missing", "normal", "query_error", "session_error"):
            with self.subTest(mode=mode):
                driver = MagicMock()
                def query(name, *args):
                    if mode == "query_error":
                        raise RuntimeError("fixture query")
                    if name == "fetch_meeting_info":
                        return {} if mode == "missing" else {"meetingNumberInt": 123}
                    return {} if name == "fetch_agenda_desc_lookup" else []
                driver.session.return_value.__enter__.return_value.execute_read.side_effect = query
                if mode == "session_error":
                    driver.session.side_effect = RuntimeError("fixture session")
                namespace = {name: name for name in queries}
                namespace.update({"closing": closing, "get_driver": lambda: driver,
                                  "_analyze_hot_sections": lambda *args: []})
                exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
                with redirect_stdout(StringIO()):
                    if mode.endswith("error"):
                        with self.assertRaisesRegex(RuntimeError, "fixture"):
                            namespace["extract_all_neo4j"]("RAN1#123")
                    else:
                        result = namespace["extract_all_neo4j"]("RAN1#123")
                        self.assertEqual(bool(result), mode == "normal")
                driver.close.assert_called_once()

    def test_focus_company_drives_selection_score_prompts_and_rendering(self):
        namespace = self.renderer()
        path = Path(__file__).with_name("generate_premeeting_review.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {"detect_conflicts", "synthesize_conflict_analysis",
                 "synthesize_executive_summary", "synthesize_recommendations"}
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                     and node.name in names]
        prompts = []
        namespace.update({"CATCH_ALL_DOMAIN": "other", "_classify_by_content": lambda text: None,
                          "_classify_agreement_domain": lambda row: "fixture domain",
                          "_bucket_agreements_by_recency": lambda rows, target: {
                              "recent": rows, "mid": [], "old": []},
                          "_llm_call": lambda prompt, **kwargs: prompts.append(prompt) or "fixture response"})
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), namespace)
        data, initial = self.inputs(namespace, (30, 5, 30, 20, False, 10))
        data.update({"tdocs": [{**data["tdocs"][0], "company": "Acme Networks"},
                               {**data["tdocs"][1], "company": "Samsung"}],
                     "priorAgreements": initial["prior_agreements"], "openFFS": initial["open_ffs"]})
        acme = namespace["detect_conflicts"](data, {}, "Acme")
        absent = namespace["detect_conflicts"](data, {}, "Other Company")
        self.assertEqual([row["company"] for row in acme[0]["focus_company_tdocs"]], ["Acme Networks"])
        self.assertEqual(absent[0]["focus_company_tdocs"], [])
        self.assertAlmostEqual(acme[0]["risk_score"] - absent[0]["risk_score"], 0.03)
        namespace["synthesize_conflict_analysis"]("RAN1#123", acme[0], True, "Acme")
        namespace["synthesize_executive_summary"]("RAN1#123", data, acme, True, "Acme")
        namespace["synthesize_recommendations"]("RAN1#123", acme, data, True, "Acme")
        for prompt in prompts:
            self.assertIn("Acme 표준팀", prompt)
            self.assertNotIn("삼성", prompt)
        report = namespace["build_report"](data, acme, {}, "", {}, "", "Acme")
        self.assertIn("Acme 제출 TDoc 상세", report)
        self.assertNotIn("Samsung 제출 TDoc 상세", report)
        self.assertNotIn("삼성TDoc", report)


class FeatureEvidenceTests(unittest.TestCase):
    @staticmethod
    def producer():
        path = Path(__file__).with_name("generate_feature_decision_report.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {"Evidence", "BandPosition", "CompanyPosition", "_normalize_value",
                 "_normalize_band", "_is_valid_position", "_dedup_positions",
                 "verify_positions", "_find_chunks_by_tdoc", "_recalculate_confidence",
                 "_dedup_and_verify_positions", "_build_baseline_comparison",
                 "_build_section0", "readiness_of", "compute_convergence", "build_report",
                 "_meeting_sort_key", "_temporal_weight", "_format_tdoc", "_set_representative",
                 "_position_from_response", "_agenda_matches", "detect_meetings",
                 "load_6g_tdoc_chunks_from_disk", "extract_kg_data", "main",
                 "build_evidence_from_agreements", "_source_to_labels"}
        namespace = {"re": re, "dataclass": dataclass, "field": field,
                     "datetime": datetime, "defaultdict": defaultdict,
                     "TDOC_MEETING_MAP": {"R1-1": "RAN1#121", "R1-2": "RAN1#122"}}
        namespace.update(OBSERVATION_HELPERS)
        from common.atomic_io import write_text_atomic
        namespace.update({"Path": Path, "json": json, "argparse": argparse,
                          "sys": sys, "os": __import__("os"), "time": SimpleNamespace(sleep=lambda _: None),
                          "write_text_atomic": write_text_atomic,
                          "DEFAULT_OUTPUT_DIR": Path("unused-fixture-output")})
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in {
                        "PARAMETERS", "PARAM_CLASSIFY_KEYWORDS", "CONVERGENCE_GREEN_MIN",
                        "CONVERGENCE_YELLOW_MIN",
                        "DEFAULT_N_MEETINGS", "_TITLE_KW_SCS", "_TITLE_KW_BW", "_BODY_KW_SCS", "_BODY_KW_BW",
                    }:
                        namespace[target.id] = ast.literal_eval(node.value)
        definitions = [n for n in tree.body
                       if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name in names]
        exec(compile(ast.Module(body=definitions, type_ignores=[]), str(path), "exec"), namespace)
        namespace["ALL_TRACKED"] = {name: [name] for name in ("Fixture", "Fixture Co", "A older", "Z newer")}
        return namespace

    @staticmethod
    def pipeline(namespace, value, content, references):
        position = namespace["CompanyPosition"](
            "Fixture Co", "channel_bandwidth", value, "propose", "high", references,
            [], "source", [namespace["BandPosition"](
                "around 7GHz", value, "propose", "high", "source")])
        chunks = {"channel_bandwidth": [{"tdocNumber": ref, "content": content}
                                        for ref in references]}
        output = StringIO()
        with redirect_stdout(output):
            verified = namespace["_dedup_and_verify_positions"]([position], chunks, {})
        namespace["_verification_output"] = output.getvalue()
        return namespace["_recalculate_confidence"](verified)

    @staticmethod
    def render(namespace, positions, kg_data=None, *, vdb_observations=None):
        kg_data = kg_data or {"agreements": [], "conclusions": [], "working_assumptions": []}
        convergences = {key: namespace["compute_convergence"](kg_data, key)
                        for key in namespace["PARAMETERS"]}
        meeting_info = {"n_scanned": 2, "included": [
            {"meeting": "RAN1#122", "tdoc_count": 1, "reason": "fixture"},
            {"meeting": "RAN1#121", "tdoc_count": 1, "reason": "fixture"}], "excluded": []}
        return namespace["build_report"](
            kg_data, positions, convergences, [], {}, {}, {}, {}, {}, meeting_info,
            vdb_observations=vdb_observations)

    def test_unverified_quantity_stays_low_through_pipeline_and_appendix(self):
        namespace = self.producer()
        for value, content in (("400", "400 MHz bandwidth"),
                               ("400 Mbps", "400 MHz bandwidth"),
                               ("400 MHz", "1400 MHz bandwidth")):
            for references in (["R1-1"], ["R1-1", "R1-2"]):
                with self.subTest(value=value, references=references):
                    positions = self.pipeline(namespace, value, content, references)
                    self.assertEqual(len(positions), 1)
                    self.assertEqual(positions[0].confidence, "low")
                    self.assertIn("[UNVERIFIED]", positions[0].llm_reasoning)
                    self.assertEqual(positions[0].evidence_tdocs, references)
                    self.assertIn("0 verified, 1 unverified", namespace["_verification_output"])
                    self.assertIn("| low | U |", self.render(namespace, positions))

    def test_verified_quantity_controls_preserve_confidence(self):
        namespace = self.producer()
        for references, expected in ((["R1-1"], "medium"), (["R1-1", "R1-2"], "high")):
            with self.subTest(references=references):
                positions = self.pipeline(namespace, "400 MHz", "400 MHz bandwidth", references)
                self.assertEqual(positions[0].confidence, expected)
                self.assertEqual(positions[0].preferred_value, "400 MHz")
                self.assertIn("[VERIFIED]", positions[0].llm_reasoning)
                self.assertIn("1 verified, 0 unverified", namespace["_verification_output"])
                self.assertIn(f"| {expected} | V |", self.render(namespace, positions))

    def test_each_band_value_has_its_own_verification(self):
        namespace = self.producer()
        position = namespace["CompanyPosition"](
            "Fixture Co", "channel_bandwidth", "200MHz", "propose", "high", ["R1-1"],
            [], "source", [namespace["BandPosition"](band, value, "propose", "high", "source")
                           for band, value in (("7GHz", "200MHz"), ("15GHz", "800MHz"))])
        with redirect_stdout(StringIO()):
            positions = namespace["_dedup_and_verify_positions"](
                [position], {"channel_bandwidth": [{"tdocNumber": "R1-1", "content": "200 MHz only"}]}, {})
        namespace["_recalculate_confidence"](positions)
        by_value = {p.preferred_value: p for p in positions}
        self.assertIn("[VERIFIED]", by_value["200 MHz"].llm_reasoning)
        self.assertIn("[UNVERIFIED]", by_value["800 MHz"].llm_reasoning)
        self.assertEqual(by_value["800 MHz"].confidence, "low")

    def test_decimal_quantities_keep_their_original_value(self):
        normalize = self.producer()["_normalize_value"]
        self.assertEqual(normalize("3.75 kHz"), "3.75 kHz")
        self.assertEqual(normalize("at least 0.5MHz"), "0.5 MHz")
        self.assertEqual(normalize("400MHz"), "400 MHz")

    def test_baseline_table_contains_only_retrieved_and_extracted_values(self):
        namespace = self.producer()
        empty = "\n".join(namespace["_build_baseline_comparison"]({}, []))
        self.assertIn("추출 후보 없음", empty)
        for invented in ("800 MHz", "400 MHz", "4배", "FFS 상태"):
            self.assertNotIn(invented, empty)
        position = namespace["CompanyPosition"]("Fixture", "channel_bandwidth", "250 MHz", "ffs", "low")
        table = "\n".join(namespace["_build_baseline_comparison"](
            {"channel_bandwidth": [{"specNumber": "38.fixture", "sectionNumber": "1.2",
                                     "text": "Synthetic 125 MHz | test"}]}, [position]))
        self.assertIn("38.fixture", table)
        self.assertIn("125 MHz \\| test", table)
        self.assertIn("250 MHz (ffs)", table)

    def test_reports_ask_for_evidence_without_fabricated_forecasts(self):
        namespace = self.producer()
        path = Path(__file__).with_name("generate_feature_decision_report.py")
        names = {"generate_risk_recommendation", "generate_lock_in_recommendation",
                 "generate_consensus_summary"}
        functions = [n for n in ast.parse(path.read_text()).body
                     if isinstance(n, ast.FunctionDef) and n.name in names]
        prompts = []
        namespace["_llm_call"] = lambda prompt, **kwargs: prompts.append(prompt) or "fixture"
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), namespace)
        namespace["generate_risk_recommendation"]({}, [], {})
        namespace["generate_lock_in_recommendation"]([], {}, [], {})
        namespace["generate_consensus_summary"]({}, [], {}, "Fixture conditional scenario")
        for prompt in prompts:
            for assumption in ("6월", "4월", "RAN1#123", "0.05", "~60%", "수억원"):
                self.assertNotIn(assumption, prompt)
        self.assertIn("발생 확률로 변환하지", prompts[0])
        self.assertIn("실제로 집계된 대역", prompts[1])
        self.assertIn("Fixture conditional scenario", prompts[2])

    def test_disk_chunk_tie_uses_numeric_meeting_recency(self):
        namespace = self.producer()
        path = Path(__file__).with_name("generate_feature_decision_report.py")
        function = next(n for n in ast.parse(path.read_text()).body
                        if isinstance(n, ast.FunctionDef) and n.name == "extract_positions_from_disk_tdocs")
        prompts = []
        namespace.update({"ALL_TRACKED": {"Fixture": []},
                          "PARAMETERS": {"channel_bandwidth": {"label": "Bandwidth",
                              "candidate_values": ["200MHz"], "search_queries": []}},
                          "_source_to_labels": lambda source: ["Fixture"],
                          "_llm_call": lambda prompt, **kwargs: prompts.append(prompt) or "{}",
                          "_parse_json_with_retry": lambda *args: {"positions": []},
                          "time": SimpleNamespace(sleep=lambda _: None)})
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
        rows = [{"tdocNumber": f"R1-old-{i}", "meetingId": "RAN1#99", "source": ["Fixture"],
                 "content": "200MHz old fixture"} for i in range(8)]
        rows.append({"tdocNumber": "R1-new", "meetingId": "RAN1#100", "source": ["Fixture"],
                     "content": "200MHz NEWEST fixture"})
        with redirect_stdout(StringIO()):
            namespace["extract_positions_from_disk_tdocs"]({"channel_bandwidth": rows})
        self.assertIn("NEWEST fixture", prompts[0])
        self.assertLess(prompts[0].index("R1-new"), prompts[0].index("R1-old"))

    def test_weight_scope_matches_unchanged_convergence_and_appendix_order(self):
        namespace = self.producer()
        kg_data = {"agreements": [{"searchContent": "bandwidth", "content": "bandwidth",
                                  "meetingNumber": "RAN1#121", "hasFFS": False}],
                   "conclusions": [{"searchContent": "bandwidth", "content": "bandwidth",
                                    "meetingNumber": "RAN1#122"}], "working_assumptions": []}
        before = namespace["compute_convergence"](kg_data, "channel_bandwidth")
        for rows in kg_data.values():
            for row in rows:
                row["meetingNumber"] = "RAN1#1"
        self.assertEqual(namespace["compute_convergence"](kg_data, "channel_bandwidth"), before)
        older = self.pipeline(namespace, "400 MHz", "400 MHz bandwidth", ["R1-1"])[0]
        newer = self.pipeline(namespace, "200 MHz", "200 MHz bandwidth", ["R1-2"])[0]
        older.company, newer.company = "A older", "Z newer"
        report = self.render(namespace, [older, newer])
        self.assertNotIn("수렴도 계산과 Position 정렬에 반영", report)
        self.assertNotIn("Position 정렬과 LLM 분석에 시간 가중치", report)
        self.assertIn("Position의 Weight 표시와 정렬에 반영", report)
        appendix = report.split("### B.1 Channel Bandwidth", 1)[1].split("### B.2", 1)[0]
        self.assertLess(appendix.index("Z newer"), appendix.index("A older"))
        self.assertIn("| 1.00 |", appendix)
        self.assertIn("| 0.85 |", appendix)

    def test_rechecking_quantity_clears_stale_status_and_matching_receipts(self):
        namespace = self.producer()
        position = self.pipeline(namespace, "400 MHz", "400 MHz bandwidth", ["R1-1", "R1-2"])[0]
        self.assertEqual(position.matched_tdocs, ["R1-1", "R1-2"])
        for value in ("400 MHz", "400 Mbps", "N/A"):
            with self.subTest(value=value), redirect_stdout(StringIO()):
                position.preferred_value = value
                position.llm_reasoning = "[VERIFIED] [UNVERIFIED] previous"
                namespace["verify_positions"]([position], {}, {})
                namespace["_recalculate_confidence"]([position])
            self.assertNotIn("[VERIFIED]", position.llm_reasoning)
            self.assertEqual(position.matched_tdocs, [])
            self.assertEqual(position.confidence, "low")

    def test_dedup_keeps_receipts_and_confidence_uses_only_matching_documents(self):
        namespace = self.producer()
        cls = namespace["CompanyPosition"]
        positions = [cls("Fixture", "channel_bandwidth", "400 MHz", "propose", confidence,
                         [reference], [reference])
                     for confidence, reference in (("high", "R1-1"), ("low", "R1-2"))]
        merged = namespace["_dedup_positions"](positions)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].evidence_tdocs, ["R1-1", "R1-2"])
        self.assertEqual(merged[0].evidence_quotes, ["R1-1", "R1-2"])
        for second_content, expected in (("400MHz", "high"), ("1400MHz", "medium")):
            with self.subTest(second_content=second_content), redirect_stdout(StringIO()):
                namespace["verify_positions"](merged, {"channel_bandwidth": [
                    {"tdocNumber": "R1-1", "content": "400 MHz"},
                    {"tdocNumber": "R1-2", "content": second_content}]}, {})
                namespace["_recalculate_confidence"](merged)
            self.assertEqual(merged[0].confidence, expected)
            self.assertEqual(merged[0].evidence_tdocs, ["R1-1", "R1-2"])

    def test_shared_response_constructor_keeps_all_receipts_and_band_values(self):
        namespace = self.producer()
        references = [f"R1-{i}" for i in range(5)]
        position = namespace["_position_from_response"]({"positions": [
            {"band_context": "7 GHz", "value": "200MHz", "stance": "propose"},
            {"band_context": "15 GHz", "value": "400MHz", "stance": "ffs"}]},
            "Fixture", "channel_bandwidth", references + references)
        self.assertEqual(position.evidence_tdocs, references)
        self.assertEqual([bp.value for bp in position.band_positions], ["200MHz", "400MHz"])
        self.assertEqual(position.preferred_value, "200MHz")
        empty = namespace["_position_from_response"]({"positions": []}, "Fixture", "channel_bandwidth", [])
        self.assertEqual((empty.preferred_value, empty.stance, empty.confidence), ("N/A", "neutral", "low"))
        self.assertEqual(namespace["_source_to_labels"]("Fixture"), ["Fixture"])

    def test_agenda_boundary_reaches_actual_detection_and_disk_loader(self):
        namespace = self.producer()
        with tempfile.TemporaryDirectory(prefix="spectra-feature-scope-") as directory:
            namespace["TDOC_PARSED_BASE"] = base = Path(directory)
            for meeting, agenda in (("RAN1#122", "11.1"), ("RAN1#123", "110.1")):
                folder = base / meeting / "R1-fixture"
                folder.mkdir(parents=True)
                (folder / "chunks.json").write_text(json.dumps({"metadata": {
                    "agendaItem": agenda, "title": "channel bandwidth", "tdocNumber": meeting},
                    "chunks": [{"content": "400 MHz channel bandwidth " * 4}]}))
            self.assertEqual([r["meeting"] for r in namespace["detect_meetings"](2)["included"]], ["RAN1#122"])
            rows = namespace["load_6g_tdoc_chunks_from_disk"](["RAN1#122", "RAN1#123"])
            self.assertEqual([r["meetingId"] for r in rows["channel_bandwidth"]], ["RAN1#122"])
            for bad in (0, -1, True, 1.5, "2"):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    namespace["detect_meetings"](bad)

    def test_company_support_is_distinct_and_ties_keep_each_candidate(self):
        namespace = self.producer()
        path = Path(__file__).with_name("generate_feature_decision_report.py")
        function = next(n for n in ast.parse(path.read_text()).body
                        if isinstance(n, ast.FunctionDef) and n.name == "generate_lock_in_recommendation")
        prompts = []
        namespace["_llm_call"] = lambda prompt, **kwargs: prompts.append(prompt) or "fixture"
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
        cls, band = namespace["CompanyPosition"], namespace["BandPosition"]
        positions = [cls(company, "channel_bandwidth", value, stance, "medium", band_positions=[
            band("around 7GHz", value, stance, "medium")])
            for company, value, stance in (("Fixture", "200 MHz", "propose"),
                ("Fixture", "200 MHz", "support"), ("Fixture Co", "400 MHz", "propose"),
                ("Fixture", "800 MHz", "ffs"))]
        namespace["generate_lock_in_recommendation"](positions, {}, [], {})
        aggregate = prompts[0].split("## 대역별 NEV Position 종합")[0]
        self.assertIn("**200 MHz** (1개사", aggregate)
        self.assertIn("**400 MHz** (1개사", aggregate)
        self.assertNotIn("800 MHz", aggregate)
        report = self.render(namespace, positions)
        table = report.split("### A.1", 1)[1].split("### A.2", 1)[0]
        self.assertIn("Fixture (propose/support) | 1개사", table)
        self.assertNotIn("| 800 MHz |", table)
        positions[0].evidence_tdocs = ["R1-1", "R1-2"]
        appendix = self.render(namespace, [positions[0]]).split("### B.1", 1)[1].split("### B.2", 1)[0]
        self.assertIn("| 1.00 |", appendix)

    def test_search_accepts_valid_body_after_short_duplicate_in_each_source(self):
        path = Path(__file__).with_name("generate_feature_decision_report.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        cases = (("search_tdoc_vectordb", False), ("search_tdoc_vectordb", True),
                 ("search_tr_vectordb", False), ("search_cr_vectordb", False),
                 ("search_ts_baseline", False))
        for name, targeted in cases:
            with self.subTest(source=name, targeted=targeted):
                namespace = self.producer()
                namespace.update({
                    "PARAMETERS": {"channel_bandwidth": {"label": "Bandwidth",
                        "search_queries": ["fixture"], "tr_queries": ["fixture"],
                        "cr_queries": ["fixture"]}},
                    "BASELINE_QUERIES": {"channel_bandwidth": ["fixture"]},
                    "ALL_TRACKED": {"Fixture": ["Fixture"]},
                    "embed_query": lambda *args: [0.0], "QdrantClient": object,
                    "Filter": SimpleNamespace, "FieldCondition": SimpleNamespace,
                    "MatchAny": SimpleNamespace, "MatchValue": SimpleNamespace,
                })
                function = next(n for n in tree.body
                                if isinstance(n, ast.FunctionDef) and n.name == name)
                exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
                bodies = ("short", "first valid body " * 5, "later duplicate body " * 5)
                hits = [SimpleNamespace(score=0.8, payload={
                    "tdocNumber": "R1-fixture", "chunkId": "same", "trSectionId": "same",
                    "sectionId": "same", "trNumber": "38.760-1", "content": body,
                    "text": body}) for body in bodies]
                client = MagicMock()
                client.query_points.side_effect = ([SimpleNamespace(points=[])] if targeted else []) + [
                    SimpleNamespace(points=hits)]
                with redirect_stdout(StringIO()):
                    if name == "search_tdoc_vectordb":
                        result = namespace[name](client, {"tdoc_company_map": {
                            "R1-fixture": ["Fixture"]}}, ["RAN1#fixture"])
                    else:
                        result = namespace[name](client)
                rows = result["channel_bandwidth"]
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0].get("content", rows[0].get("text")), bodies[1])
                self.assertEqual(client.query_points.call_count, 2 if targeted else 1)

    @staticmethod
    def search_namespace():
        namespace = FeatureEvidenceTests.producer()
        namespace.update({
            "PARAMETERS": {"channel_bandwidth": {"label": "Bandwidth",
                "search_queries": ["fixture"], "tr_queries": ["fixture"],
                "cr_queries": ["fixture"]}},
            "BASELINE_QUERIES": {"channel_bandwidth": ["fixture"]},
            "ALL_TRACKED": {}, "embed_query": MagicMock(return_value=[0.0]),
            "QdrantClient": object, "Filter": SimpleNamespace,
            "FieldCondition": SimpleNamespace, "MatchAny": SimpleNamespace,
            "MatchValue": SimpleNamespace,
        })
        path = Path(__file__).with_name("generate_feature_decision_report.py")
        names = {"search_tdoc_vectordb", "search_tr_vectordb", "search_cr_vectordb", "search_ts_baseline"}
        functions = [node for node in ast.parse(path.read_text()).body
                     if isinstance(node, ast.FunctionDef) and node.name in names]
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), namespace)
        return namespace

    def test_search_observations_distinguish_empty_embedding_and_query_failures(self):
        sources = (("search_tdoc_vectordb", "ran1_tdoc_chunks"),
                   ("search_tr_vectordb", "ran1_tr_sections"),
                   ("search_cr_vectordb", "ran1_cr_chunks"),
                   ("search_ts_baseline", "ran1_ts_sections"))
        for function, collection in sources:
            for failure in (None, "embedding", "query"):
                with self.subTest(source=function, failure=failure):
                    namespace = self.search_namespace()
                    observations = namespace["_new_vdb_observations"]()
                    client = MagicMock()
                    client.query_points.return_value = SimpleNamespace(points=[])
                    if failure == "embedding":
                        namespace["embed_query"].side_effect = OSError("private transport detail")
                    elif failure == "query":
                        client.query_points.side_effect = OSError("private transport detail")
                    output = StringIO()
                    with redirect_stdout(output):
                        if function == "search_tdoc_vectordb":
                            result = namespace[function](client, {}, ["RAN1#fixture"], observations=observations)
                        else:
                            result = namespace[function](client, observations=observations)
                    row = observations[collection]
                    self.assertEqual(result, {"channel_bandwidth": []})
                    self.assertEqual(row["embedding_attempts"], 1)
                    expected_queries = 0 if failure == "embedding" else (2 if failure == "query" and function == "search_tdoc_vectordb" else 1)
                    self.assertEqual(row["query_attempts"], expected_queries)
                    self.assertEqual(row["completed_queries"], 1 if failure is None else 0)
                    self.assertEqual(row["embedding_failures"], int(failure == "embedding"))
                    self.assertEqual(row["query_failures"], expected_queries if failure == "query" else 0)
                    self.assertEqual(namespace["_vdb_observation_state"](row), "성공" if failure is None else "실패")
                    self.assertNotIn("private transport detail", output.getvalue())
                    self.assertNotIn("private transport detail", json.dumps(observations))
                    for other, other_row in observations.items():
                        if other != collection:
                            self.assertEqual(namespace["_vdb_observation_state"](other_row), "미실행")

    def test_tdoc_fallback_records_partial_failure_and_keeps_meeting_scope(self):
        namespace = self.search_namespace()
        observations = namespace["_new_vdb_observations"]()
        client = MagicMock()
        client.query_points.side_effect = [OSError("private proxy detail"), SimpleNamespace(points=[])]
        with redirect_stdout(StringIO()):
            rows = namespace["search_tdoc_vectordb"](client, {}, ["RAN1#fixture"], observations=observations)
        self.assertEqual(rows, {"channel_bandwidth": []})
        row = observations["ran1_tdoc_chunks"]
        self.assertEqual((row["query_attempts"], row["completed_queries"], row["query_failures"]), (2, 1, 1))
        self.assertEqual(namespace["_vdb_observation_state"](row), "부분 실패")
        for call in client.query_points.call_args_list:
            condition = call.kwargs["query_filter"].must[0]
            self.assertEqual((condition.key, condition.match.any), ("meetingId", ["RAN1#fixture"]))
        self.assertIn("should", vars(client.query_points.call_args_list[0].kwargs["query_filter"]))
        self.assertNotIn("should", vars(client.query_points.call_args_list[1].kwargs["query_filter"]))

    def test_report_preserves_each_collection_observation_and_safe_error_kind(self):
        namespace = self.producer()
        observations = namespace["_new_vdb_observations"]()
        observe = namespace["_observe_vdb_call"]
        observe(observations, "ran1_tdoc_chunks", "query", lambda: [])
        for collection in ("ran1_tr_sections", "ran1_cr_chunks"):
            with self.assertRaises(OSError):
                observe(observations, collection, "query", MagicMock(side_effect=OSError("private secret")))
        observe(observations, "ran1_cr_chunks", "query", lambda: [])
        observations["ran1_ts_sections"]["blocked_by"] = "선행 검색 중단 (OSError)"
        report = self.render(namespace, [], vdb_observations=observations)
        cover = report.split("### VectorDB 검색 상태", 1)[1].split("## 목차", 1)[0]
        for collection, state in (("ran1_tdoc_chunks", "성공"), ("ran1_tr_sections", "실패"),
                                  ("ran1_cr_chunks", "부분 실패"), ("ran1_ts_sections", "미실행")):
            self.assertIn(f"| `{collection}` | {state}", cover)
        self.assertIn("**VectorDB 근거 입력**: 없음", report)
        self.assertIn("정상 조회는 빈 응답도 포함", cover)
        self.assertNotIn("private secret", report)
        for heading, expected in (("## 부록 D:", "성공"), ("## 부록 F:", "실패"),
                                  ("## 부록 G:", "미실행"), ("## 부록 H:", "부분 실패")):
            appendix = report.split(heading, 1)[1].split("\n## ", 1)[0]
            self.assertIn("**검색 상태**: " + expected, appendix)

    def test_owned_kg_driver_closes_for_session_and_each_query_error(self):
        namespace = self.producer()
        path = Path(__file__).with_name("generate_feature_decision_report.py")
        function = next(n for n in ast.parse(path.read_text()).body
                        if isinstance(n, ast.FunctionDef) and n.name == "extract_kg_data")
        names = {n.id for n in ast.walk(function) if isinstance(n, ast.Name) and n.id.startswith("fetch_")}
        namespace.update({name: name for name in names})
        for error in (OSError, KeyboardInterrupt):
            for position in range(8):
                driver = MagicMock()
                namespace["get_neo4j_driver"] = lambda: driver
                if position == 0:
                    driver.session.side_effect = error("fixture")
                else:
                    driver.session.return_value.__enter__.return_value.execute_read.side_effect = \
                        [[]] * (position - 1) + [error("fixture")]
                with self.subTest(error=error.__name__, position=position), self.assertRaises(error):
                    namespace["extract_kg_data"](["RAN1#122"])
                driver.close.assert_called_once_with()

    @staticmethod
    def main_fixture(namespace, directory):
        namespace.update({"extract_kg_data": MagicMock(return_value={"tdoc_company_map": {}}),
            "detect_meetings": MagicMock(return_value={"included": [{"meeting": "RAN1#122", "reason": "fixture"}],
                "excluded": [], "scan_summary": "fixture"}),
            "load_6g_tdoc_chunks_from_disk": MagicMock(return_value={}),
            "build_report": MagicMock(return_value="fixture report")})
        for name in ("search_tdoc_vectordb", "search_tr_vectordb", "search_cr_vectordb", "search_ts_baseline"):
            namespace[name] = MagicMock(return_value={})
        namespace["get_qdrant_client"] = MagicMock(return_value=MagicMock())
        namespace["compute_convergence"] = lambda data, key: {"parameter": key, "score": 0, "readiness": "fixture"}
        return ["feature", "--no-llm", "--output-dir", str(directory)], namespace["get_qdrant_client"].return_value

    def test_actual_main_closes_vector_client_on_each_search_failure(self):
        for error in (OSError, KeyboardInterrupt):
            for name in ("search_tdoc_vectordb", "search_tr_vectordb", "search_cr_vectordb", "search_ts_baseline"):
                with self.subTest(error=error.__name__, search=name), tempfile.TemporaryDirectory() as directory:
                    namespace = self.producer()
                    argv, client = self.main_fixture(namespace, directory)
                    namespace[name].side_effect = error("fixture")
                    with patch.object(sys, "argv", argv), redirect_stdout(StringIO()):
                        if error is KeyboardInterrupt:
                            with self.assertRaises(error):
                                namespace["main"]()
                            self.assertEqual(list(Path(directory).iterdir()), [])
                        else:
                            namespace["main"]()
                            self.assertEqual(len(list(Path(directory).glob("*.md"))), 1)
                            observations = namespace["build_report"].call_args.kwargs["vdb_observations"]
                            collection = {"search_tdoc_vectordb": "ran1_tdoc_chunks",
                                          "search_tr_vectordb": "ran1_tr_sections",
                                          "search_cr_vectordb": "ran1_cr_chunks",
                                          "search_ts_baseline": "ran1_ts_sections"}[name]
                            self.assertEqual(namespace["_vdb_observation_state"](observations[collection]), "실패")
                            self.assertEqual(observations[collection]["error_types"], ["OSError"])
                            # Unexpected search-stage errors still discard all VDB inputs.
                            self.assertEqual(namespace["build_report"].call_args.args[4:8], ({}, {}, {}, {}))
                            namespace["load_6g_tdoc_chunks_from_disk"].assert_called_once()
                    client.close.assert_called_once_with()

    def test_main_records_unexecuted_sources_when_connection_fails_and_keeps_disk_fallback(self):
        namespace = self.producer()
        with tempfile.TemporaryDirectory() as directory:
            argv, client = self.main_fixture(namespace, directory)
            namespace["get_qdrant_client"].side_effect = OSError("private connection secret")
            output = StringIO()
            with patch.object(sys, "argv", argv), redirect_stdout(output):
                namespace["main"]()
            self.assertEqual(len(list(Path(directory).glob("*.md"))), 1)
            observations = namespace["build_report"].call_args.kwargs["vdb_observations"]
            for row in observations.values():
                self.assertEqual(namespace["_vdb_observation_state"](row), "미실행")
                self.assertEqual(row["query_attempts"], 0)
                self.assertEqual(row["blocked_by"], "연결 실패 (OSError)")
            namespace["load_6g_tdoc_chunks_from_disk"].assert_called_once()
            namespace["search_tdoc_vectordb"].assert_not_called()
            client.close.assert_not_called()
            self.assertNotIn("private connection secret", output.getvalue())

    def test_actual_main_rejects_nonpositive_meetings_before_creating_output(self):
        with tempfile.TemporaryDirectory() as directory:
            for value in ("0", "-1"):
                namespace = self.producer()
                target = Path(directory) / "must-not-exist"
                argv, client = self.main_fixture(namespace, target)
                with self.subTest(value=value), patch.object(sys, "argv", argv + ["--meetings", value]), \
                        patch.object(sys, "stderr", StringIO()), self.assertRaises(SystemExit) as error:
                    namespace["main"]()
                self.assertEqual(error.exception.code, 2)
                self.assertFalse(target.exists())
                namespace["get_qdrant_client"].assert_not_called()
                namespace["extract_kg_data"].assert_not_called()

    def test_main_preserves_existing_report_on_atomic_fault_and_allows_retry(self):
        from common import atomic_io
        with tempfile.TemporaryDirectory() as directory:
            namespace = self.producer()
            argv, client = self.main_fixture(namespace, directory)
            class FixedDatetime:
                @staticmethod
                def now():
                    return datetime(2000, 1, 1)
            namespace["datetime"] = FixedDatetime
            target = Path(directory) / "feature_decision_6g_v6_20000101_0000.md"
            target.write_text("previous")
            for error in (OSError, KeyboardInterrupt):
                for operation in ("fsync", "replace"):
                    with self.subTest(error=error.__name__, operation=operation), \
                            patch.object(sys, "argv", argv), redirect_stdout(StringIO()), \
                            patch.object(atomic_io.os, operation, side_effect=error("fixture")), self.assertRaises(error):
                        namespace["main"]()
                    self.assertEqual(target.read_text(), "previous")
                    self.assertEqual(list(Path(directory).iterdir()), [target])
            with patch.object(sys, "argv", argv), redirect_stdout(StringIO()):
                namespace["main"]()
            self.assertEqual(target.read_text(), "fixture report")
            self.assertEqual(client.close.call_count, 5)


class ModulationEvidenceTests(unittest.TestCase):
    @staticmethod
    def producer():
        path = Path(__file__).with_name("generate_modulation_decision_report.py")
        tree = ast.parse(path.read_text())
        names = {"TechniqueStance", "ModulationPosition", "ModulationEvidence", "_normalize_technique",
                 "_dedup_modulation_positions", "_build_section0", "build_report", "_meeting_sort_key",
                 "_format_tdoc", "_temporal_weight", "_is_modulation_relevant_agenda",
                 "compute_modulation_convergence", "generate_modulation_lock_in_recommendation",
                 "generate_modulation_company_analysis", "generate_modulation_risk_assessment",
                 "_agenda_matches", "verify_modulation_positions", "_find_chunks_by_tdoc",
                 "_text_contains_technique", "_technique_aliases", "_recalculate_modulation_confidence",
                  "extract_kg_data", "detect_meetings", "load_modulation_tdoc_chunks_from_disk", "main",
                  "_process_modulation_llm_response"}
        constants = {"TECHNIQUE_SYNONYMS", "MODULATION_STRICT_KEYWORDS", "REPORT_VERSION",
                     "_MODULATION_AGENDA_WHITELIST", "STANCE_ICON", "_TITLE_KW_MOD", "_BODY_KW_MOD",
                     "DEFAULT_N_MEETINGS"}
        namespace = {"re": re, "dataclass": dataclass, "field": field, "datetime": datetime,
                     "defaultdict": defaultdict, "TDOC_MEETING_MAP": {}, "Path": Path,
                     "argparse": argparse, "json": json, "sys": sys,
                     "os": __import__("os"), "time": SimpleNamespace(sleep=lambda _: None),
                     "DEFAULT_OUTPUT_DIR": Path("unused-fixture-output")}
        namespace.update(OBSERVATION_HELPERS)
        from common.atomic_io import write_text_atomic
        namespace["write_text_atomic"] = write_text_atomic
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in constants
                                                  for t in node.targets):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in constants:
                        namespace[target.id] = ast.literal_eval(node.value)
        namespace["_ALIAS_TO_CANONICAL"] = {alias.lower(): canon for canon, row in
            namespace["TECHNIQUE_SYNONYMS"].items() for alias in row["aliases"]}
        namespace["_ALIAS_WB_PATTERNS"] = {alias.lower(): re.compile(
            (r"\b" + re.escape(alias) + r"\b") if len(alias) <= 4 else re.escape(alias), re.I)
            for row in namespace["TECHNIQUE_SYNONYMS"].values() for alias in row["aliases"]}
        definitions = [n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name in names]
        exec(compile(ast.Module(body=definitions, type_ignores=[]), str(path), "exec"), namespace)
        return namespace

    @staticmethod
    def search_namespace():
        namespace = ModulationEvidenceTests.producer()
        namespace.update({
            "MODULATION_SEARCH_QUERIES": ["fixture"], "MODULATION_TR_QUERIES": ["fixture"],
            "MODULATION_CR_QUERIES": ["fixture"], "MODULATION_BASELINE_QUERIES": ["fixture"],
            "ALL_TRACKED": {}, "embed_query": MagicMock(return_value=[0.0]),
            "QdrantClient": object, "Filter": SimpleNamespace,
            "FieldCondition": SimpleNamespace, "MatchAny": SimpleNamespace,
            "MatchValue": SimpleNamespace,
        })
        path = Path(__file__).with_name("generate_modulation_decision_report.py")
        names = {"search_tdoc_vectordb", "search_tr_vectordb", "search_cr_vectordb", "search_ts_baseline", "_source_to_labels"}
        functions = [node for node in ast.parse(path.read_text()).body
                     if isinstance(node, ast.FunctionDef) and node.name in names]
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), namespace)
        return namespace

    def test_actual_searches_distinguish_empty_embedding_and_query_failures(self):
        sources = (("search_tdoc_vectordb", "ran1_tdoc_chunks"),
                   ("search_tr_vectordb", "ran1_tr_sections"),
                   ("search_cr_vectordb", "ran1_cr_chunks"),
                   ("search_ts_baseline", "ran1_ts_sections"))
        for function, collection in sources:
            for failure in (None, "embedding", "query"):
                with self.subTest(source=function, failure=failure):
                    namespace = self.search_namespace()
                    observations = new_vdb_observations()
                    client = MagicMock()
                    client.query_points.return_value = SimpleNamespace(points=[])
                    if failure == "embedding":
                        namespace["embed_query"].side_effect = OSError("private transport detail")
                    elif failure == "query":
                        client.query_points.side_effect = OSError("private transport detail")
                    output = StringIO()
                    with redirect_stdout(output):
                        if function == "search_tdoc_vectordb":
                            result = namespace[function](client, {}, ["RAN1#fixture"], observations=observations)
                        else:
                            result = namespace[function](client, observations=observations)
                    row = observations[collection]
                    self.assertEqual(result, [])
                    self.assertEqual(row["embedding_attempts"], 1)
                    expected = 0 if failure == "embedding" else (2 if failure == "query" and function == "search_tdoc_vectordb" else 1)
                    self.assertEqual(row["query_attempts"], expected)
                    self.assertEqual(row["completed_queries"], int(failure is None))
                    self.assertEqual(row["embedding_failures"], int(failure == "embedding"))
                    self.assertEqual(row["query_failures"], expected if failure == "query" else 0)
                    self.assertEqual(vdb_observation_state(row), "성공" if failure is None else "실패")
                    self.assertNotIn("private transport detail", output.getvalue())
                    self.assertNotIn("private transport detail", json.dumps(observations))
                    for other, other_row in observations.items():
                        if other != collection:
                            self.assertEqual(vdb_observation_state(other_row), "미실행")

    def test_actual_tdoc_retry_preserves_meeting_scope_and_records_partial_failure(self):
        namespace = self.search_namespace()
        observations = new_vdb_observations()
        client = MagicMock()
        client.query_points.side_effect = [OSError("private proxy detail"), SimpleNamespace(points=[])]
        with redirect_stdout(StringIO()):
            self.assertEqual(namespace["search_tdoc_vectordb"](
                client, {}, ["RAN1#fixture"], observations=observations), [])
        row = observations["ran1_tdoc_chunks"]
        self.assertEqual((row["query_attempts"], row["completed_queries"], row["query_failures"]), (2, 1, 1))
        self.assertEqual(vdb_observation_state(row), "부분 실패")
        for call in client.query_points.call_args_list:
            condition = call.kwargs["query_filter"].must[0]
            self.assertEqual((condition.key, condition.match.any), ("meetingId", ["RAN1#fixture"]))
        self.assertIn("should", vars(client.query_points.call_args_list[0].kwargs["query_filter"]))
        self.assertNotIn("should", vars(client.query_points.call_args_list[1].kwargs["query_filter"]))

    def test_actual_report_displays_source_states_and_only_retained_input_collections(self):
        namespace = self.producer()
        observations = new_vdb_observations()
        observe_vdb_call(observations, "ran1_tdoc_chunks", "query", lambda: [])
        observe_vdb_call(observations, "ran1_tr_sections", "query", lambda: [])
        for collection in ("ran1_tr_sections", "ran1_cr_chunks"):
            with self.assertRaises(OSError):
                observe_vdb_call(observations, collection, "query", MagicMock(side_effect=OSError("private secret")))
        tdocs = [{"tdocNumber": "R1-fixture", "content": "synthetic content " * 5, "source": []}]
        report = namespace["build_report"](
            {}, [], namespace["compute_modulation_convergence"]({}), [], tdocs, [], [], [], {},
            vdb_observations=observations)
        cover = report.split("### VectorDB 검색 상태", 1)[1].split("## 목차", 1)[0]
        for collection, state in (("ran1_tdoc_chunks", "성공"), ("ran1_tr_sections", "부분 실패"),
                                  ("ran1_cr_chunks", "실패"), ("ran1_ts_sections", "미실행")):
            self.assertIn(f"| `{collection}` | {state}", cover)
        self.assertIn("**VectorDB 근거 입력**: ran1_tdoc_chunks\n", report)
        self.assertIn("정상 조회는 빈 응답도 포함", cover)
        self.assertIn("그전에 회수한 VectorDB 근거를 유지", cover)
        self.assertNotIn("private secret", report)
        for heading, expected in (("## 부록 E:", "성공"), ("## 부록 G:", "부분 실패"),
                                  ("## 부록 H:", "미실행")):
            appendix = report.split(heading, 1)[1].split("\n## ", 1)[0]
            self.assertIn("**검색 상태**: " + expected, appendix)

    def test_actual_main_retains_completed_search_input_after_later_stage_error(self):
        namespace = self.producer()
        actual_search = self.search_namespace()["search_tdoc_vectordb"]
        with tempfile.TemporaryDirectory() as directory:
            argv, client = self.main_fixture(namespace, directory)
            client.query_points.return_value = SimpleNamespace(points=[SimpleNamespace(
                score=0.8, payload={"tdocNumber": "R1-fixture", "chunkId": "fixture",
                    "content": "synthetic modulation content " * 4})])
            namespace["search_tdoc_vectordb"] = actual_search
            namespace["search_tr_vectordb"].side_effect = OSError("private transport secret")
            output = StringIO()
            with patch.object(sys, "argv", argv), redirect_stdout(output):
                namespace["main"]()
            inputs = namespace["build_report"].call_args
            self.assertEqual(inputs.args[4][0]["tdocNumber"], "R1-fixture")
            self.assertEqual(inputs.args[5:8], ([], [], []))
            observations = inputs.kwargs["vdb_observations"]
            self.assertEqual(vdb_observation_state(observations["ran1_tdoc_chunks"]), "성공")
            self.assertEqual(vdb_observation_state(observations["ran1_tr_sections"]), "실패")
            self.assertEqual(observations["ran1_ts_sections"]["blocked_by"], "선행 검색 중단 (OSError)")
            namespace["load_modulation_tdoc_chunks_from_disk"].assert_called_once()
            namespace["search_cr_vectordb"].assert_not_called()
            client.close.assert_called_once_with()
            self.assertEqual(len(list(Path(directory).glob("*.md"))), 1)
            self.assertNotIn("private transport secret", output.getvalue())

    def test_actual_main_connection_failure_records_unexecuted_sources_and_disk_fallback(self):
        namespace = self.producer()
        with tempfile.TemporaryDirectory() as directory:
            argv, client = self.main_fixture(namespace, directory)
            namespace["get_qdrant_client"].side_effect = OSError("private connection secret")
            output = StringIO()
            with patch.object(sys, "argv", argv), redirect_stdout(output):
                namespace["main"]()
            observations = namespace["build_report"].call_args.kwargs["vdb_observations"]
            self.assertTrue(all(vdb_observation_state(row) == "미실행" for row in observations.values()))
            self.assertTrue(all(row["blocked_by"] == "연결 실패 (OSError)" for row in observations.values()))
            namespace["search_tdoc_vectordb"].assert_not_called()
            namespace["load_modulation_tdoc_chunks_from_disk"].assert_called_once()
            client.close.assert_not_called()
            self.assertEqual(len(list(Path(directory).glob("*.md"))), 1)
            self.assertNotIn("private connection secret", output.getvalue())

    def test_response_keeps_all_distinct_document_references(self):
        namespace = self.producer()
        references = [f"R1-{index}" for index in range(5)]
        for stances in ([{"technique": "GS"}], [], [{"technique": ""}]):
            with self.subTest(stances=stances), redirect_stdout(StringIO()):
                positions = []
                namespace["_process_modulation_llm_response"](
                    {"technique_stances": stances}, "Fixture",
                    references + references, positions, "fixture")
                self.assertEqual(positions[0].evidence_tdocs, references)

    def test_search_accepts_valid_body_after_short_duplicate(self):
        path = Path(__file__).with_name("generate_modulation_decision_report.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        cases = (
            ("search_tdoc_vectordb", "chunkId", "content", "MODULATION_SEARCH_QUERIES"),
            ("search_tr_vectordb", "trSectionId", "text", "MODULATION_TR_QUERIES"),
            ("search_cr_vectordb", "chunkId", "text", "MODULATION_CR_QUERIES"),
            ("search_ts_baseline", "sectionId", "text", "MODULATION_BASELINE_QUERIES"),
        )
        for name, identity, body, queries in cases:
            functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                         and n.name in {name, "_source_to_labels"}]
            namespace = dict(
                QdrantClient=object, Filter=SimpleNamespace, FieldCondition=SimpleNamespace,
                MatchAny=SimpleNamespace, MatchValue=SimpleNamespace,
                time=SimpleNamespace(sleep=lambda _: None), ALL_TRACKED={},
                embed_query=lambda *_: [0.0], **{queries: ["first", "second", "third"]})
            namespace.update(OBSERVATION_HELPERS)
            exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), namespace)
            for first in ("short", "first valid body " * 5):
                with self.subTest(search=name, first=first):
                    texts = iter((first, "second valid body " * 5, "third valid body " * 5))

                    def query(**kwargs):
                        payload = {identity: "same", body: next(texts),
                                   "tdocNumber": "R1-fixture", "trNumber": "38.760-1",
                                   "specNumber": "38.211", "sectionNumber": "1"}
                        return SimpleNamespace(points=[SimpleNamespace(payload=payload, score=0.9)])

                    client = SimpleNamespace(query_points=query)
                    rows = (namespace[name](client, {}, ["RAN1#1"])
                            if name == "search_tdoc_vectordb" else namespace[name](client))
                    self.assertEqual(len(rows), 1)
                    expected = "second valid body " * 5 if first == "short" else first
                    self.assertEqual(rows[0][body], expected)

    def test_short_aliases_and_hybrid_names_keep_identity(self):
        normalize = self.producer()["_normalize_technique"]
        for text in ("BPSK", "processing", "message"):
            self.assertIsNone(normalize(text))
        self.assertEqual(normalize("GS+PS hybrid scheme"), "Hybrid")
        self.assertEqual(normalize("probabilistic shaping scheme"), "PS")
        self.assertEqual(normalize("GS technique"), "GS")

    def test_conflicting_primary_keeps_each_stance_and_claim_in_report(self):
        namespace = self.producer()
        stance, position = namespace["TechniqueStance"], namespace["ModulationPosition"]
        rows = [position("Fixture", [stance("GS", ["1D"], "prefer", ["claim one"], "same quote")], "GS"),
                position("Fixture", [stance("GS", ["2D"], "prefer", ["claim two"], "same quote"),
                                     stance("GS", [], "oppose", [], "other quote")], "PS")]
        merged = namespace["_dedup_modulation_positions"](rows)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].primary_preference, "neutral")
        self.assertEqual(merged[0].technique_stances[0].performance_claims, ["claim one", "claim two"])
        self.assertEqual(merged[0].technique_stances[0].subtypes, ["1D", "2D"])
        report = namespace["build_report"]({}, merged, namespace["compute_modulation_convergence"]({}),
                                            [], [], [], [], [], {}, None)
        appendix = report.split("## 부록 B: 전체 Position 목록", 1)[1].split("## 부록 C:", 1)[0]
        self.assertIn("Fixture", appendix)
        self.assertIn("✅ / ❌", appendix)
        self.assertIn("claim one", report)
        self.assertIn("claim two", report)
        self.assertNotIn("1024QAM (Rel-17)", report)
        self.assertNotIn("RAN#106", report)
        self.assertIn("Primary 기법명 원문 출현", report)
        prompts = []
        namespace["_llm_call"] = lambda prompt, **kwargs: prompts.append(prompt) or "fixture"
        convergence = namespace["compute_modulation_convergence"]({})
        namespace["generate_modulation_lock_in_recommendation"](merged, convergence, {})
        namespace["generate_modulation_company_analysis"](merged, {})
        namespace["generate_modulation_risk_assessment"]({}, merged, convergence)
        for prompt in prompts:
            self.assertIn("Fixture", prompt)
            self.assertNotIn("6월", prompt)

    def test_rechecking_current_source_clears_previous_verification_and_confidence(self):
        namespace = self.producer()
        position = namespace["ModulationPosition"]("Fixture", primary_preference="GS",
                                                    evidence_tdocs=["R1-one", "R1-two"])
        namespace["TDOC_MEETING_MAP"] = {"R1-one": "RAN1#121", "R1-two": "RAN1#122"}
        verify, confidence = namespace["verify_modulation_positions"], namespace["_recalculate_modulation_confidence"]
        with redirect_stdout(StringIO()):
            verify([position], [{"tdocNumber": "R1-one", "content": "geometric shaping"}], [])
            confidence([position])
            self.assertTrue(position.verified)
            self.assertEqual(position.confidence, "high")
            for primary in ("unknown technique", "GS", "neutral"):
                position.primary_preference = primary
                position.verified = True
                position.llm_reasoning = "[VERIFIED] previous result"
                position.confidence = "high"
                verify([position], [], [])
                confidence([position])
                self.assertFalse(position.verified)
                self.assertNotIn("[VERIFIED]", position.llm_reasoning)
                self.assertEqual(position.confidence, "low")

    def test_agenda_boundary_reaches_actual_detection_and_disk_loader(self):
        namespace = self.producer()
        with tempfile.TemporaryDirectory(prefix="spectra-modulation-scope-") as directory:
            namespace["TDOC_PARSED_BASE"] = base = Path(directory)
            for meeting, agenda in (("RAN1#122", "11.4.1"), ("RAN1#123", "11.40")):
                folder = base / meeting / "R1-fixture"
                folder.mkdir(parents=True)
                (folder / "chunks.json").write_text(json.dumps({"metadata": {
                    "agendaItem": agenda, "title": "modulation", "tdocNumber": meeting},
                    "chunks": [{"content": "geometric shaping " * 5}]}))
            info = namespace["detect_meetings"](2)
            self.assertEqual([r["meeting"] for r in info["included"]], ["RAN1#122"])
            rows = namespace["load_modulation_tdoc_chunks_from_disk"](["RAN1#122", "RAN1#123"])
            self.assertEqual([r["meetingId"] for r in rows], ["RAN1#122"])
            for bad in (0, -1, True, 1.5, "2"):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    namespace["detect_meetings"](bad)
        for agenda in ("11.4", "11.4.1", "10.4", "", "N/A"):
            self.assertTrue(namespace["_is_modulation_relevant_agenda"]({"agendaNumber": agenda}))
        for agenda in ("11.40", "10.40", "111.4"):
            self.assertFalse(namespace["_is_modulation_relevant_agenda"]({"agendaNumber": agenda}))

    def test_owned_kg_driver_closes_for_session_and_each_query_error(self):
        namespace = self.producer()
        path = Path(__file__).with_name("generate_modulation_decision_report.py")
        function = next(n for n in ast.parse(path.read_text()).body
                        if isinstance(n, ast.FunctionDef) and n.name == "extract_kg_data")
        names = {n.id for n in ast.walk(function) if isinstance(n, ast.Name) and n.id.startswith("fetch_")}
        namespace.update({name: name for name in names})
        for error in (OSError, KeyboardInterrupt):
            for position in range(8):
                driver = MagicMock()
                namespace["get_neo4j_driver"] = lambda: driver
                if position == 0:
                    driver.session.side_effect = error("fixture")
                else:
                    driver.session.return_value.__enter__.return_value.execute_read.side_effect = \
                        [[]] * (position - 1) + [error("fixture")]
                with self.subTest(error=error.__name__, position=position), self.assertRaises(error):
                    namespace["extract_kg_data"](["RAN1#122"])
                driver.close.assert_called_once_with()

    @staticmethod
    def main_fixture(namespace, directory):
        namespace.update({"extract_kg_data": MagicMock(return_value={}),
            "detect_meetings": MagicMock(return_value={"included": [{"meeting": "RAN1#122", "reason": "fixture"}],
                "excluded": [], "scan_summary": "fixture"}),
            "load_modulation_tdoc_chunks_from_disk": MagicMock(return_value=[]),
            "build_modulation_evidence": MagicMock(return_value=[]), "build_report": MagicMock(return_value="fixture report")})
        for name in ("search_tdoc_vectordb", "search_tr_vectordb", "search_cr_vectordb", "search_ts_baseline"):
            namespace[name] = MagicMock(return_value=[])
        namespace["get_qdrant_client"] = MagicMock(return_value=MagicMock())
        argv = ["modulation", "--no-llm", "--output-dir", str(directory)]
        return argv, namespace["get_qdrant_client"].return_value

    def test_actual_main_closes_owned_vector_client_on_each_search_failure(self):
        for error in (OSError, KeyboardInterrupt):
            for name in ("search_tdoc_vectordb", "search_tr_vectordb", "search_cr_vectordb", "search_ts_baseline"):
                with self.subTest(error=error.__name__, search=name), tempfile.TemporaryDirectory() as directory:
                    namespace = self.producer()
                    argv, client = self.main_fixture(namespace, directory)
                    namespace[name].side_effect = error("fixture")
                    with patch.object(sys, "argv", argv), redirect_stdout(StringIO()):
                        if error is KeyboardInterrupt:
                            with self.assertRaises(error):
                                namespace["main"]()
                            self.assertEqual(list(Path(directory).iterdir()), [])
                        else:
                            namespace["main"]()
                            self.assertEqual(len(list(Path(directory).glob("*.md"))), 1)
                    client.close.assert_called_once_with()

    def test_actual_main_preserves_existing_report_on_atomic_fault_and_allows_retry(self):
        from common import atomic_io
        with tempfile.TemporaryDirectory() as directory:
            namespace = self.producer()
            argv, client = self.main_fixture(namespace, directory)
            class FixedDatetime:
                @staticmethod
                def now():
                    return datetime(2000, 1, 1)
            namespace["datetime"] = FixedDatetime
            target = Path(directory) / "modulation_decision_6g_v1_20000101_0000.md"
            target.write_text("previous")
            for error in (OSError, KeyboardInterrupt):
                for operation in ("fsync", "replace"):
                    with self.subTest(error=error.__name__, operation=operation), \
                            patch.object(sys, "argv", argv), redirect_stdout(StringIO()), \
                            patch.object(atomic_io.os, operation, side_effect=error("fixture")), self.assertRaises(error):
                        namespace["main"]()
                    self.assertEqual(target.read_text(), "previous")
                    self.assertEqual(list(Path(directory).iterdir()), [target])
            with patch.object(sys, "argv", argv), redirect_stdout(StringIO()):
                namespace["main"]()
            self.assertEqual(target.read_text(), "fixture report")
            self.assertEqual(client.close.call_count, 5)

    def test_weight_uses_latest_receipt_and_convergence_displays_count_rule(self):
        namespace = self.producer()
        namespace["TDOC_MEETING_MAP"] = {"older": "RAN1#121", "newer": "RAN1#122"}
        position = namespace["ModulationPosition"]("Fixture", primary_preference="GS", evidence_tdocs=["older", "newer"])
        info = {"included": [{"meeting": "RAN1#122", "tdoc_count": 1, "reason": "fixture"},
                             {"meeting": "RAN1#121", "tdoc_count": 1, "reason": "fixture"}], "excluded": []}
        kg = {"agreements": [{"agendaNumber": "11.4", "content": "modulation scheme"}] * 3}
        convergence = namespace["compute_modulation_convergence"](kg)
        self.assertEqual((convergence["readiness"], convergence["score"]), ("🟢 Green", 0.85))
        report = namespace["build_report"]({}, [position], convergence, [], [], [], [], [], {}, info)
        self.assertIn("| 1.00 |", report)
        self.assertIn("Weight 표시와 정렬", report)
        self.assertIn("Green 0.85", report)
        self.assertIn("집계 기준", convergence["narrative"])


class TrendEvidenceTests(unittest.TestCase):
    @staticmethod
    def producer(actual_validation=False):
        path = Path(__file__).with_name("generate_trend_report.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {"classify_agenda_trend", "_sample_domain_agreements", "compute_ffs_convergence",
                 "aggregate_spec_mentions", "compute_spec_domain_matrix",
                 "_findings_has_truncation_critical", "generate_llm_strategy_report",
                 "generate_llm_manager_report", "generate_llm_engineer_report", "_format_tr_impact_table",
                 "_summarize_spec_changes", "_sample_spec_changes", "_validate_llm", "compute_ffs_ratio", "classify_maturity",
                 "extract_all", "main", "_fetch_vdb_parallel", "_meeting_short", "_fmt_num",
                 "build_report_strategy", "build_report_manager", "build_report_engineer"}
        functions = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))
                     and (node.name in names or node.name == "VectorDBClient")]
        namespace = {"re": re, "defaultdict": defaultdict, "_REL20_ERA_MEETINGS": set(),
                     "_build_prefix_table": lambda meeting: [("9.2", "AI/ML"), ("10.", "fixture")],
                     "_classify_with_fallback": lambda agenda, meeting: "fixture",
                     "argparse": argparse, "sys": sys, "Path": Path, "time": time,
                     "datetime": datetime, "_HARDCODED_ACRONYMS": {},
                     "_check_acronym_hallucination": lambda text, _: ([], text),
                     "_check_formality_mixing": lambda text: [],
                     "_check_formula_artifacts": lambda text: ([], text),
                     "_collect_used_acronyms": lambda text, _: []}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), namespace)
        if not actual_validation:
            namespace["_validate_llm"] = lambda text, acronym_dict: (text, [])
        return namespace

    def test_agenda_prefix_respects_number_boundaries(self):
        classify = self.producer()["classify_agenda_trend"]
        self.assertEqual(classify("9.2.1", "RAN1#120"), "AI/ML")
        self.assertEqual(classify("9.2", "RAN1#120"), "AI/ML")
        self.assertEqual(classify("9.20", "RAN1#120"), "기타")
        self.assertEqual(classify("10.4", "RAN1#120"), "fixture")

    def test_sample_limit_numeric_recency_and_rng_isolation(self):
        import random
        sample = self.producer()["_sample_domain_agreements"]
        items = [{"mn": mn, "resolutionId": f"AGR-{i}", "hasFFS": i % 2 == 0}
                 for i, mn in enumerate(["RAN1#99"] * 7 + ["RAN1#100", "RAN1#100b"])]
        state = random.getstate()
        for limit in (0, 1, 2, 3, 4, 5, 8):
            with self.subTest(limit=limit):
                result = sample({"fixture": items}, "fixture", limit)
                self.assertLessEqual(len(result), limit)
                if limit:
                    self.assertEqual(result[0]["mn"], "RAN1#100b")
        self.assertEqual(random.getstate(), state)

    def test_ffs_increase_from_zero_is_divergence(self):
        compute = self.producer()["compute_ffs_convergence"]
        population = {"fixture": {"new": {"agr": 10}, "old": {"agr": 10}}}
        result = compute(population, {"fixture": {"new": 2, "old": 0}}, ["new", "old"])
        self.assertEqual(result["fixture"]["trend"], "발산")

    def test_spec_mentions_preserve_part_and_reject_partial_identifiers(self):
        namespace = self.producer()
        rows = [{"mn": "new", "agendaNumber": "9.2", "content":
                 "138.214 38.2149 38.521-1 38.214 38.214 38.214a"}]
        matrix = namespace["aggregate_spec_mentions"](rows, ["new"])
        self.assertEqual(matrix, {"38.521-1": {"new": 1}, "38.214": {"new": 1}})
        domains = namespace["compute_spec_domain_matrix"](rows, ["new"])
        self.assertEqual(domains, {"38.521-1": {"fixture": 1}, "38.214": {"fixture": 1}})

    def test_retry_accepts_tuple_and_actual_finding_shape(self):
        retry = self.producer()["_findings_has_truncation_critical"]
        self.assertTrue(retry([SimpleNamespace(severity=SimpleNamespace(value="CRITICAL"),
                                              check_type="too_short")]))
        self.assertTrue(retry([("CRITICAL", "truncation", "fixture")]))
        self.assertFalse(retry([SimpleNamespace(severity="CRITICAL", check_type="약어 환각")]))

    def test_all_role_prompts_keep_empty_sources_and_observations_distinct(self):
        namespace = self.producer()
        prompts = []
        namespace["_llm_call"] = lambda prompt, **kwargs: prompts.append(prompt) or "fixture"
        data = {"overview": []}
        aggregated = {"domainMatrix": {}}
        for role in ("strategy", "manager", "engineer"):
            namespace[f"generate_llm_{role}_report"](data, aggregated, ["RAN1#123"], {})
        for prompt in prompts:
            self.assertNotIn("최소 3회 이상", prompt)
            self.assertNotIn("최소 5회 이상", prompt)
            self.assertNotIn("458건", prompt)
            self.assertNotIn("40dB", prompt)
            self.assertIn("입력에 없는 수치·일정·결정 이유·원문 인용을 보충하지 마세요", prompt)
            self.assertIn("연결된 후속 결정", prompt)


    def test_every_query_and_session_failure_closes_owned_driver(self):
        for stage in range(-1, 16):
            for error in (OSError, KeyboardInterrupt):
                with self.subTest(stage=stage, error=error.__name__), redirect_stdout(StringIO()):
                    namespace = self.producer()
                    driver = MagicMock()
                    namespace["get_driver"] = lambda: driver
                    function = namespace["extract_all"]
                    callbacks = {name for name in function.__code__.co_names if name.startswith("fetch_")}
                    namespace.update({name: name for name in callbacks})
                    session = driver.session.return_value.__enter__.return_value
                    if stage == -1:
                        driver.session.side_effect = error("fixture")
                    else:
                        calls = [0]
                        def execute(name, *args):
                            index = calls[0]
                            calls[0] += 1
                            if index == stage:
                                raise error("fixture")
                            return [{"meetingNumber": "RAN1#123"}] if index == 0 else []
                        session.execute_read.side_effect = execute
                    with self.assertRaises(error):
                        function(1, "all")
                    driver.close.assert_called_once()

    def test_invalid_extraction_scope_and_empty_database_fail_early(self):
        namespace = self.producer()
        factory = MagicMock()
        namespace["get_driver"] = factory
        for count in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                namespace["extract_all"](count)
        with self.assertRaises(ValueError):
            namespace["extract_all"](1, "unknown")
        factory.assert_not_called()
        driver = MagicMock()
        factory.return_value = driver
        driver.session.return_value.__enter__.return_value.execute_read.return_value = []
        namespace["fetch_target_meetings"] = "target"
        with redirect_stdout(StringIO()), self.assertRaisesRegex(ValueError, "회의가 없습니다"):
            namespace["extract_all"](1)
        driver.close.assert_called_once()
        driver.session.return_value.__enter__.return_value.execute_read.assert_called_once()

    def test_qdrant_probe_cleanup_normal_and_interrupt(self):
        for error in (None, OSError, KeyboardInterrupt):
            with self.subTest(error=error), redirect_stdout(StringIO()):
                namespace = self.producer()
                client = MagicMock()
                namespace["QdrantClient"] = MagicMock(return_value=client)
                if error:
                    client.get_collections.side_effect = error("fixture")
                if error is not None:
                    with self.assertRaises(error):
                        namespace["VectorDBClient"]()
                else:
                    instance = namespace["VectorDBClient"]()
                    self.assertTrue(instance.available)
                    instance.close()
                    instance.close()
                client.close.assert_called_once()

    def test_actual_vector_search_preserves_filters_empty_results_and_failure_identity(self):
        namespace = self.producer()
        client = MagicMock()
        client.query_points.return_value = SimpleNamespace(points=[])
        namespace.update(QdrantClient=lambda **kwargs: client,
                         Filter=SimpleNamespace, FieldCondition=SimpleNamespace, MatchValue=SimpleNamespace,
                         embed_query_local=MagicMock(return_value=[1.0, 0.0]))
        vdb = namespace["VectorDBClient"]()
        self.assertEqual(vdb.search("ran1_ts_sections", "fixture", filters={"specNumber": "38.fixture"}), [])
        condition = client.query_points.call_args.kwargs["query_filter"].must[0]
        self.assertEqual((condition.key, condition.match.value), ("specNumber", "38.fixture"))
        for stage in ("embedding", "query"):
            for fault in (OSError("private credential"), KeyboardInterrupt()):
                with self.subTest(stage=stage, fault=type(fault).__name__):
                    namespace["embed_query_local"].side_effect = fault if stage == "embedding" else None
                    client.query_points.side_effect = fault if stage == "query" else None
                    client.query_points.reset_mock()
                    output = StringIO()
                    with redirect_stdout(output), self.assertRaises(type(fault)) as raised:
                        vdb.search("ran1_ts_sections", "fixture")
                    self.assertIs(raised.exception, fault)
                    self.assertNotIn("private credential", output.getvalue())
                    if stage == "embedding":
                        client.query_points.assert_not_called()
        client.query_points.reset_mock()
        with self.assertRaises(ValueError):
            vdb.search("unknown", "fixture")
        vdb.close()
        with self.assertRaises(RuntimeError):
            vdb.search("ran1_ts_sections", "fixture")
        client.query_points.assert_not_called()
        client.close.assert_called_once()

    def test_actual_parallel_search_propagates_future_failures_and_keeps_normal_empty(self):
        from concurrent.futures import ThreadPoolExecutor, as_completed
        namespace = self.producer()
        namespace.update(ThreadPoolExecutor=ThreadPoolExecutor, as_completed=as_completed)
        queries = [{"key": "synthetic", "collection": "ran1_ts_sections", "query": "fixture",
                    "limit": 3, "filters": {"specNumber": "38.fixture"}}]
        search = MagicMock(return_value=[])
        vdb = SimpleNamespace(search=search)
        parallel = namespace["_fetch_vdb_parallel"]
        self.assertEqual(parallel(vdb, []), {})
        search.assert_not_called()
        self.assertEqual(parallel(vdb, queries, max_workers=1), {"synthetic": []})
        search.assert_called_once_with("ran1_ts_sections", "fixture", limit=3,
                                       filters={"specNumber": "38.fixture"})
        for fault in (OSError("private credential"), KeyboardInterrupt()):
            with self.subTest(fault=type(fault).__name__):
                search.side_effect = fault
                with self.assertRaises(type(fault)) as raised:
                    parallel(vdb, queries, max_workers=1)
                self.assertIs(raised.exception, fault)

    def test_style_findings_preserve_meaning_and_tables_have_own_headers(self):
        validate = self.producer(actual_validation=True)["_validate_llm"]
        text = ("시험 FFS로 남아있습니다. 근거를 보여줍니다. " * 20
                + "\n| A | B |\n|---|---|\n| a | b |\n\n"
                  "| C | D | E |\n|---|---|---|\n| c | d | e |")
        fixed, findings = validate(text, {})
        self.assertEqual(fixed, text)
        self.assertTrue(any(item[1] == "repetition" for item in findings))
        self.assertFalse(any(item[1] == "table_mismatch" for item in findings))
        _, findings = validate(text + "\n| missing | cell |", {})
        self.assertTrue(any(item[1] == "table_mismatch" for item in findings))

    def test_spec_totals_deduplicate_cross_section_links_in_prompt_and_tables(self):
        namespace = self.producer()
        agreement = {"resolutionId": "AGR-1", "hasFFS": True, "snippet": "source"}
        cr = {"crNumber": "CR-1", "mn": "RAN1#123", "crTitle": "source"}
        sections = {sid: {"agreements": [agreement], "crs": [cr]}
                    for sid in ("38.214-1", "38.214-2")}
        self.assertEqual(namespace["_summarize_spec_changes"](sections), (2, 1, 1, 1))
        aggregated = {"specSectionChanges": {"38.214": sections}}
        namespace["_llm_call"] = lambda prompt, **kwargs: prompt
        prompt, _ = namespace["generate_llm_engineer_report"]({}, aggregated, ["RAN1#123"], {})
        self.assertIn("변경섹션 2, Agr 1, CR 1, FFS 1", prompt)
        report = namespace["build_report_engineer"]({"meetingNumbers": ["RAN1#123"]}, aggregated, {}, {}, False)
        self.assertEqual(report.count("| 38.214 | 2 | 1 | 1 | 1 |"), 2)
        self.assertIn("2개 섹션 참조", report)

    def test_missing_denominator_renders_as_unobserved_in_all_report_tables(self):
        namespace = self.producer()
        row = {"mn": "RAN1#123", "totalAgr": 0, "ffsCount": 0, "agrCount": 0,
               "tdocTotal": 0, "conCount": 0, "waCount": 0}
        ratios = namespace["compute_ffs_ratio"]([row])
        self.assertIsNone(ratios[0]["ffsRatio"])
        data = {"meetingNumbers": [row["mn"]], "overview": [row]}
        aggregated = {"domainMatrix": {}, "topCompanies": [], "ffsRatios": ratios}
        for role in ("strategy", "manager"):
            report = namespace[f"build_report_{role}"](data, aggregated, {}, {}, False)
            self.assertIn("자료없음", report)
            self.assertNotIn("0.0%", report)
        self.assertNotIn("WI 종료", namespace["classify_maturity"]("fixture", "-100%", 0, 0, "유지")[1])

    def main_fixture(self, output, *, use_llm=False):
        from common.atomic_io import publish_text_set
        namespace = self.producer()
        data = {key: [] for key in ("domainRaw", "releaseTrend", "companyTdocs", "companyReflections",
                "moderator", "specMentionsRaw", "ffsTrend", "companyDomainRaw", "tdocTypeRaw",
                "ffsDomainRaw", "agreementDetails", "crSectionRaw", "agrSectionChain")}
        data["meetingNumbers"] = ["RAN1#123"]
        namespace.update(axis=SimpleNamespace(PROJECT_ROOT=output), extract_all=lambda **kwargs: data,
                         _load_content_synonyms=lambda: {}, publish_text_set=publish_text_set)
        for name in namespace["main"].__code__.co_names:
            if name.startswith(("aggregate_", "compute_")):
                namespace[name] = lambda *args, **kwargs: {}
        for role in ("strategy", "manager", "engineer"):
            namespace[f"build_report_{role}"] = lambda *args: "new report"
            namespace[f"generate_llm_{role}_report"] = lambda *args, **kwargs: ("fixture", [])
            namespace[f"_fetch_vdb_{role}"] = lambda *args, **kwargs: "fixture context"
        args = ["fixture", "--persona", "all", "--output-dir", str(output)]
        if not use_llm:
            args.append("--no-llm")
        return namespace, args

    def test_main_rejects_nonpositive_cli_before_clients_and_output(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "new"
            namespace, args = self.main_fixture(output)
            namespace["extract_all"] = MagicMock()
            for option in ("--count", "--top-companies"):
                for number in ("0", "-1"):
                    with patch.object(sys, "argv", args + [option, number]), \
                            patch("sys.stderr", StringIO()), self.assertRaises(SystemExit) as error:
                        namespace["main"]()
                    self.assertEqual(error.exception.code, 2)
            namespace["extract_all"].assert_not_called()
            self.assertFalse(output.exists())

    def test_main_closes_qdrant_at_each_context_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            for role in ("strategy", "manager", "engineer"):
                for error in (OSError, KeyboardInterrupt):
                    with self.subTest(role=role, error=error.__name__):
                        output = Path(temp) / f"{role}-{error.__name__}"
                        namespace, args = self.main_fixture(output, use_llm=True)
                        client = MagicMock(available=True)
                        namespace["VectorDBClient"] = lambda: client
                        namespace[f"_fetch_vdb_{role}"] = MagicMock(side_effect=error("fixture"))
                        with patch.object(sys, "argv", args), redirect_stdout(StringIO()), self.assertRaises(error):
                            namespace["main"]()
                        client.close.assert_called_once()
                        self.assertFalse(output.exists())
            namespace, args = self.main_fixture(Path(temp) / "success", use_llm=True)
            client = MagicMock(available=True)
            namespace["VectorDBClient"] = lambda: client
            with patch.object(sys, "argv", args), redirect_stdout(StringIO()):
                namespace["main"]()
            client.close.assert_called_once()

    def test_actual_main_client_and_parallel_failures_preserve_report_set_and_skip_synthesis(self):
        from concurrent.futures import ThreadPoolExecutor, as_completed
        filenames = ("trend_report_RAN1_123_RAN1_123.md", "meeting_brief_RAN1_123_RAN1_123.md",
                     "spec_impact_RAN1_123_RAN1_123.md")
        for existing in (False, True):
            for stage in ("connection", "embedding", "query"):
                for fault in (OSError("private credential"), KeyboardInterrupt()):
                    with self.subTest(existing=existing, stage=stage, fault=type(fault).__name__), tempfile.TemporaryDirectory() as temp:
                        output = Path(temp) / "reports"
                        if existing:
                            output.mkdir()
                            for name in filenames:
                                (output / name).write_text("Existing " + name)
                        namespace, argv = self.main_fixture(output, use_llm=True)
                        client = MagicMock()
                        client.get_collections.side_effect = fault if stage == "connection" else None
                        client.query_points.return_value = SimpleNamespace(points=[])
                        client.query_points.side_effect = fault if stage == "query" else None
                        namespace.update(QdrantClient=lambda **kwargs: client,
                            ThreadPoolExecutor=ThreadPoolExecutor, as_completed=as_completed,
                            embed_query_local=MagicMock(return_value=[1.0, 0.0],
                                side_effect=fault if stage == "embedding" else None))
                        # main이 실제 client → 실제 병렬 수집기 → 실제 search를 거칩니다.
                        def fetch(vdb, *args, **kwargs):
                            namespace["_fetch_vdb_parallel"](vdb, [{"key": "synthetic",
                                "collection": "ran1_ts_sections", "query": "fixture"}], max_workers=1)
                            return ""
                        namespace["_fetch_vdb_strategy"] = fetch
                        synthesis = MagicMock(return_value=("fixture", []))
                        namespace["generate_llm_strategy_report"] = synthesis
                        printed = StringIO()
                        with patch.object(sys, "argv", argv), redirect_stdout(printed), self.assertRaises(type(fault)) as raised:
                            namespace["main"]()
                        self.assertIs(raised.exception, fault)
                        synthesis.assert_not_called()
                        self.assertNotIn("private credential", printed.getvalue())
                        client.close.assert_called_once()
                        if existing:
                            self.assertEqual(sorted(path.name for path in output.iterdir()), sorted(filenames))
                            for name in filenames:
                                self.assertEqual((output / name).read_text(), "Existing " + name)
                        else:
                            self.assertFalse(output.exists())

    def test_actual_main_empty_queries_finish_and_explicit_modes_do_not_open_clients(self):
        from concurrent.futures import ThreadPoolExecutor, as_completed
        for mode in ("empty", "no-llm", "no-vectordb"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                output = Path(temp) / "reports"
                namespace, argv = self.main_fixture(output, use_llm=mode != "no-llm")
                if mode == "no-vectordb":
                    argv.append("--no-vectordb")
                client = MagicMock()
                client.query_points.return_value = SimpleNamespace(points=[])
                factory = MagicMock(return_value=client)
                namespace.update(QdrantClient=factory, ThreadPoolExecutor=ThreadPoolExecutor,
                    as_completed=as_completed, embed_query_local=MagicMock(return_value=[1.0, 0.0]))
                def fetch(vdb, *args, **kwargs):
                    result = namespace["_fetch_vdb_parallel"](vdb, [{"key": "synthetic",
                        "collection": "ran1_ts_sections", "query": "fixture"}], max_workers=1)
                    self.assertEqual(result, {"synthetic": []})
                    return ""
                for role in ("strategy", "manager", "engineer"):
                    namespace[f"_fetch_vdb_{role}"] = fetch
                with patch.object(sys, "argv", argv), redirect_stdout(StringIO()):
                    namespace["main"]()
                self.assertEqual(len(list(output.iterdir())), 3)
                if mode == "empty":
                    self.assertEqual(client.query_points.call_count, 3)
                    client.close.assert_called_once()
                else:
                    factory.assert_not_called()
                    namespace["embed_query_local"].assert_not_called()
                    client.query_points.assert_not_called()

    def test_main_report_set_rolls_back_each_replacement_and_allows_retry(self):
        from common import atomic_io
        filenames = ("trend_report_RAN1_123_RAN1_123.md", "meeting_brief_RAN1_123_RAN1_123.md",
                     "spec_impact_RAN1_123_RAN1_123.md")
        for selected in filenames:
            for after in (False, True):
                for error in (OSError, KeyboardInterrupt):
                    with self.subTest(file=selected, after=after, error=error.__name__), tempfile.TemporaryDirectory() as temp:
                        output = Path(temp)
                        namespace, args = self.main_fixture(output)
                        for filename in filenames:
                            (output / filename).write_text("old " + filename)
                        replace = atomic_io.os.replace
                        failed = [False]
                        def fail_once(source, target):
                            if Path(target) == output / selected and not failed[0]:
                                failed[0] = True
                                if after:
                                    replace(source, target)
                                raise error("fixture")
                            return replace(source, target)
                        with patch.object(sys, "argv", args), redirect_stdout(StringIO()), \
                                patch.object(atomic_io.os, "replace", side_effect=fail_once), self.assertRaises(error):
                            namespace["main"]()
                        self.assertTrue(failed[0])
                        self.assertEqual(sorted(path.name for path in output.iterdir()), sorted(filenames))
                        for filename in filenames:
                            self.assertEqual((output / filename).read_text(), "old " + filename)
                        with patch.object(sys, "argv", args), redirect_stdout(StringIO()):
                            namespace["main"]()
                        self.assertTrue(all((output / name).read_text() == "new report" for name in filenames))


if __name__ == "__main__":
    unittest.main()
