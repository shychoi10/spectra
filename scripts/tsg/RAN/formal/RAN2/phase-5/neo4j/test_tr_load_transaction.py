#!/usr/bin/env python3
"""A selected TR and its required assertion/release links publish together."""
import ast
import os
import sys
import contextlib
import csv
import io
import json
import tempfile
import logging
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest import mock

WG = os.environ.get("SPECTRA_TEST_WG", "RAN2")
if WG not in {"RAN2", "RAN4", "RAN5"}:
    raise ValueError("SPECTRA_TEST_WG must select RAN2, RAN4 or RAN5")
SOURCE = Path(__file__).parents[3] / WG / "phase-5/neo4j/01_load_tr_ontology.py"


class TRTransaction(unittest.TestCase):
    def test_latest_release_replaces_selected_report_edges_all_five_wgs(self):
        """실제 관계 함수가 선택 TR의 이전 연결만 교체하는지 확인한다."""
        formal = SOURCE.parents[3]

        class ReleaseSession:
            # TARGET_RELEASE 쓰기만 대역 처리한다. Spec 판본 관계는 별도 보존 대상이다.
            def __init__(self):
                self.links = {"38.991": {"tdoc:release/Rel_18"},
                              "38.992": {"tdoc:release/Rel_18"},
                              "38.993": {"tdoc:release/Rel_17"},
                              "38.994": {"tdoc:release/Rel_17"},
                              "38.995": {"tdoc:release/Rel_17"}}
                self.other_links = {("38.991", "RELATED_TO_WORK_ITEM", "synthetic-wi")}
                self.variant_links = {("synthetic-spec-Rel-18", "SPEC_IN_RELEASE", "Rel-18")}
                self.calls = []

            def run(self, query, **params):
                self.calls.append((query, params))
                number, release_id = params["trNumber"], params["releaseId"]
                if "DELETE" in query:
                    # 이 대역은 TR 번호·관계 형식으로 한정한 삭제만 허용한다.
                    if ("TARGET_RELEASE" not in query or "TechnicalReport" not in query
                            or "$trNumber" not in query or "DETACH DELETE" in query):
                        raise AssertionError("선택 TR의 TARGET_RELEASE 범위를 벗어난 삭제")
                    self.links[number].intersection_update({release_id})
                if re.search(r"MERGE\s*\(tr\)-\[:TARGET_RELEASE\]->\(r\)", query):
                    self.links[number].add(release_id)
                return SimpleNamespace(single=lambda: {"cnt": 1})

        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            with self.subTest(wg=wg):
                path = formal / wg / "phase-5/neo4j/01_load_tr_ontology.py"
                name = "create_tr_release_relations" if wg == "RAN1" else "create_target_release"
                names = {name, "_release_name", "_release_id", "uri_to_id"}
                nodes = [n for n in ast.parse(path.read_text()).body
                         if isinstance(n, ast.FunctionDef) and n.name in names]
                env = {"re": re, "logger": logging.getLogger("synthetic-release"),
                       "reference_identifier": lambda value: value}
                exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
                rows = [{"trNumber": number, "targetRelease": release}
                        for number, release in (("38.991", "Rel-19"), ("38.992", "Rel-18"))]
                rows.extend({"trNumber": number, "targetRelease": release}
                            for number, release in (("38.994", ""), ("38.995", "unknown")))
                if wg in {"RAN2", "RAN3"}:
                    rows = [{"@type": "TechnicalReport",
                             **{f"tdoc:{key}": value for key, value in row.items()}}
                            for row in rows]
                elif wg == "RAN4":
                    rows = [{"@type": "TechnicalReport", **row} for row in rows]
                session = ReleaseSession()
                self.assertEqual(env[name](session, rows), 2)
                self.assertEqual(session.links, {"38.991": {"tdoc:release/Rel_19"},
                    "38.992": {"tdoc:release/Rel_18"}, "38.993": {"tdoc:release/Rel_17"},
                    "38.994": {"tdoc:release/Rel_17"}, "38.995": {"tdoc:release/Rel_17"}})
                self.assertEqual(session.other_links,
                                 {("38.991", "RELATED_TO_WORK_ITEM", "synthetic-wi")})
                self.assertEqual(session.variant_links,
                                 {("synthetic-spec-Rel-18", "SPEC_IN_RELEASE", "Rel-18")})
                self.assertTrue(all(params["trNumber"] in {"38.991", "38.992"}
                                    for _, params in session.calls))

    def test_tsg_release_replacement_preserves_creation_and_unselected_edges(self):
        """TSG 전용 Release 생성과 선택 TR 연결 교체·재실행을 함께 확인한다."""
        path = SOURCE.parents[3] / "TSG_RAN/phase-5/neo4j/01_load_tr_ontology.py"
        node = next(n for n in ast.parse(path.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == "create_target_release")
        env = {"logger": logging.getLogger("synthetic-tsg-release"),
               "reference_identifier": lambda value: value}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), env)

        class ReleaseSession:
            # Release와 TARGET_RELEASE 쓰기 경계만 처리하며 전체 Cypher 실행을 흉내 내지 않는다.
            def __init__(self):
                self.releases = {"Rel-17", "Rel-18"}
                self.links = {("38.991", "Rel-18"): object(),
                              ("38.992", "Rel-18"): object(),
                              ("38.993", "Rel-17"): object()}
                self.other_links = {("38.991", "RELATED_TO_WORK_ITEM", "synthetic-wi")}
                self.variant_links = {("synthetic-spec-Rel-18", "SPEC_IN_RELEASE", "Rel-18")}
                self.calls = []

            def run(session, query, **params):
                session.calls.append((query, params))
                number, release = params["trNumber"], params["releaseName"]
                self.assertRegex(query,
                    r"MERGE\s*\(r:Release\s*\{releaseName:\s*\$releaseName\}\)")
                self.assertRegex(query,
                    r"MATCH\s*\(tr:TechnicalReport\s*\{trNumber:\s*\$trNumber\}\)")
                session.releases.add(release)
                if "DELETE" in query:
                    # 현재 endpoint 관계를 다시 만들거나 다른 관계를 지우는 쿼리는 허용하지 않는다.
                    match = re.search(
                        r"OPTIONAL\s+MATCH\s*\(tr\)-\[(\w+):TARGET_RELEASE\]"
                        r"->\((\w+)(?::Release)?\)", query)
                    self.assertIsNotNone(match)
                    relation, previous = match.groups()
                    self.assertRegex(query, rf"WHERE\s+{previous}\s*<>\s*r\b")
                    self.assertRegex(query, rf"DELETE\s+{relation}\b")
                    self.assertNotIn("DETACH DELETE", query)
                    session.links = {key: value for key, value in session.links.items()
                                     if key[0] != number or key[1] == release}
                self.assertRegex(query, r"MERGE\s*\(tr\)-\[:TARGET_RELEASE\]->\(r\)")
                session.links.setdefault((number, release), object())
                return SimpleNamespace(single=lambda: {"cnt": 1})

        session = ReleaseSession()
        unselected_edge = session.links[("38.993", "Rel-17")]
        unchanged_edge = session.links[("38.992", "Rel-18")]
        graph = [{"@type": "TechnicalReport", "tdoc:trNumber": number,
                  "tdoc:targetRelease": release}
                 for number, release in (("38.991", "Rel-19"), ("38.992", "Rel-18"))]
        for attempt in range(2):
            with self.subTest(attempt=attempt):
                self.assertEqual(env["create_target_release"](session, graph), 2)
                self.assertEqual(session.releases, {"Rel-17", "Rel-18", "Rel-19"})
                self.assertEqual(set(session.links), {("38.991", "Rel-19"),
                    ("38.992", "Rel-18"), ("38.993", "Rel-17")})
                self.assertIs(session.links[("38.992", "Rel-18")], unchanged_edge)
                self.assertIs(session.links[("38.993", "Rel-17")], unselected_edge)
                if attempt == 0:
                    changed_edge = session.links[("38.991", "Rel-19")]
                else:
                    self.assertIs(session.links[("38.991", "Rel-19")], changed_edge)
                self.assertEqual(session.other_links,
                                 {("38.991", "RELATED_TO_WORK_ITEM", "synthetic-wi")})
                self.assertEqual(session.variant_links,
                                 {("synthetic-spec-Rel-18", "SPEC_IN_RELEASE", "Rel-18")})
        self.assertEqual(len(session.calls), 4)
        self.assertTrue(all(params["trNumber"] in {"38.991", "38.992"}
                            for _, params in session.calls))

    def test_missing_valid_release_endpoint_refuses_commit_all_five_wgs(self):
        """유효한 Release 참조가 연결되지 않으면 데이터 트랜잭션을 게시하지 않는다."""
        formal = SOURCE.parents[3]
        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            with self.subTest(wg=wg), contextlib.redirect_stdout(io.StringIO()):
                path = formal / wg / "phase-5/neo4j/01_load_tr_ontology.py"
                node = next(n for n in ast.parse(path.read_text()).body
                            if isinstance(n, ast.FunctionDef) and n.name == "main")
                tx = mock.MagicMock()
                tx.__enter__.return_value = tx
                session = mock.MagicMock()
                session.__enter__.return_value = session
                session.begin_transaction.return_value = tx
                driver = SimpleNamespace(session=lambda: session, close=mock.Mock(),
                                         verify_connectivity=lambda: None)
                report = {"@type": "TechnicalReport", "trNumber": "38.991",
                          "targetRelease": "Rel-19", "tdoc:targetRelease": "Rel-19"}
                graph = [report]
                env = dict(logger=logging.getLogger("synthetic-release"), re=re, sys=sys,
                    PROJECT_ROOT=Path("."), INSTANCES_DIR=Path("unused"),
                    load_jsonld=lambda *a, **kw: (graph if not a or a[0] == "technical_reports.jsonld"
                                                else []),
                    validate_input_graphs=lambda *a: None, load_tr_workitem_mapping=lambda: {},
                    assess_impacts=lambda *a: None,
                    GraphDatabase=SimpleNamespace(driver=lambda *a, **kw: driver),
                    NEO4J_URI="unused", NEO4J_USER="unused", NEO4J_PASSWORD="unused",
                    NEO4J_AUTH=("unused", "unused"), create_indexes=lambda _: None,
                    load_tr_nodes=lambda *a: 1, load_impact_nodes=lambda *a: 0,
                    load_trimpact_nodes=lambda *a: 0, load_dynamic_specs=lambda *a: 0,
                    create_release_nodes=lambda *a: 1,
                    create_tr_impact_relations=lambda *a: 0,
                    create_impact_spec_relations=lambda *a: 0,
                    create_impact_section_relations=lambda *a: 0,
                    create_tr_release_relations=lambda *a: 0,
                    create_tr_workitem_relations=lambda *a, **kw: 0,
                    create_tr_reference_relations=lambda *a: 0,
                    create_has_tr_impact=lambda *a: 0, create_impacts_spec=lambda *a: 0,
                    create_target_release=lambda *a: 0, create_references_tr=lambda *a: 0,
                    verify=lambda *a: None, reference_identifier=lambda value: value,
                    _release_name=lambda row: row.get("targetRelease", ""))
                if wg in {"RAN2", "RAN3", "RAN4"}:
                    env["load_jsonld"] = lambda: {"@graph": graph}
                if wg == "RAN5":
                    env.update(json=json, TR_PATH="reports", IMPACT_PATH="impacts",
                        open=lambda name, **kw: io.StringIO(json.dumps(
                            graph if name == "reports" else [])))
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), env)
                with self.assertRaises(SystemExit if wg == "RAN1" else RuntimeError):
                    env["main"]()
                tx.commit.assert_not_called()
                driver.close.assert_called_once_with()

    def test_owned_rp_metadata_replaces_previous_generation_all_five_wgs(self):
        fields = ("studyItemRpNumber", "workItemRpNumber")
        formal = SOURCE.parents[3]

        class PropertySession:
            """Apply the two SET assignments at the database I/O boundary."""
            def __init__(self):
                self.nodes = {"38.999": {"externalNote": "keep"}}

            def run(self, query, **params):
                rows = params.get("batch", [params])
                for row in rows:
                    node = self.nodes.setdefault(row["trNumber"], {})
                    for field in fields:
                        if re.search(rf"\b(?:t|tr)\.{field}\s*=", query):
                            value = row[field]
                            if value is None or value == "":
                                node.pop(field, None)
                            else:
                                node[field] = value
                return SimpleNamespace(single=lambda: {"cnt": len(rows)})

        def function(path, name, *, constants=(), **env):
            tree = ast.parse(path.read_text())
            nodes = [n for n in tree.body if (
                isinstance(n, ast.FunctionDef) and n.name == name
                or isinstance(n, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id in constants
                    for target in n.targets))]
            exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
            return env[name]

        scenarios = {
            "not_found": ([], (None, None)),
            "ambiguous": (["Study Item RP-111111", "Study Item RP-333333",
                           "Work Item RP-222222", "Work Item RP-444444"], (None, None)),
            "one_role_retained": (["Study Item RP-111111", "Study Item RP-333333",
                                   "Work Item RP-222222"], (None, "RP-222222")),
        }
        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            phase = formal / wg / "phase-5"
            loader = function(phase / "neo4j/01_load_tr_ontology.py", "load_tr_nodes",
                              re=re, BATCH_SIZE=500, logger=logging.getLogger("synthetic-rp"))
            generate = lambda reports: [{"@type": "TechnicalReport", **row} for row in reports]
            extract = None
            if wg in {"RAN2", "RAN3"}:
                parser = phase / "tr-parser/01_parse_tr_docs.py"
                extract = function(parser, "extract_rp_numbers", re=re,
                    constants=("_SI_LABEL", "_WI_LABEL", "_LS_LABEL"),
                    docx_text=SimpleNamespace(final_text=lambda paragraph: paragraph))
                generate = function(phase / "tr-parser/02_generate_tr_jsonld.py",
                                    "generate_tr_instances", re=re)
            for name, (paragraphs, expected) in scenarios.items():
                with self.subTest(wg=wg, scenario=name):
                    session = PropertySession()
                    report = {"trNumber": "38.999", "trVersion": "19.0.0",
                              "trTitle": "Synthetic TR", "trStatus": "Completed",
                              "scope": "Synthetic scope", "targetRelease": "Rel-19",
                              fields[0]: "RP-111111", fields[1]: "RP-222222"}
                    loader(session, generate([report]))
                    self.assertEqual([session.nodes["38.999"][field] for field in fields],
                                     ["RP-111111", "RP-222222"])
                    if extract is not None:
                        actual = extract(None, doc=SimpleNamespace(paragraphs=paragraphs))
                        self.assertEqual(actual, expected)
                    else:
                        actual = expected
                    report.update(dict(zip(fields, actual)))
                    rows = generate([report])
                    if wg in {"RAN2", "RAN3"}:
                        for field, value in zip(fields, actual):
                            self.assertEqual(f"tdoc:{field}" in rows[0], value is not None)
                    loader(session, rows)
                    expected_node = {"externalNote": "keep", **{
                        field: value for field, value in zip(fields, expected) if value is not None}}
                    self.assertEqual(session.nodes["38.999"], expected_node)

    def test_required_links_and_verification_fail_before_commit(self):
        node = next(n for n in ast.parse(SOURCE.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'main')
        graph = [{"@type": "TechnicalReport", "tdoc:targetRelease": "Rel-19", "targetRelease": "Rel-19", "hasTRImpact": [{"@id": "impact:synthetic"}]}, {"@type": "TRImpact"}]
        for failure in ('impact', 'release', 'verify', None):
            with self.subTest(failure=failure):
                tx = mock.MagicMock()
                tx.__enter__.return_value = tx
                session = mock.MagicMock()
                session.__enter__.return_value = session
                session.begin_transaction.return_value = tx
                driver = SimpleNamespace(session=lambda: session, close=mock.Mock(), verify_connectivity=lambda: None)
                writers = []
                def writer(db, _):
                    writers.append(db)
                def verify(db):
                    writers.append(db)
                    if failure == 'verify':
                        raise RuntimeError('synthetic verification failure')
                env = dict(logger=logging.getLogger('synthetic-tr-loader'), re=re, PROJECT_ROOT=Path('.'),
                    load_jsonld=lambda: {'@graph': graph}, assess_impacts=lambda *a: None,
                    GraphDatabase=SimpleNamespace(driver=lambda *a, **kw: driver),
                    NEO4J_URI='unused', NEO4J_USER='unused', NEO4J_PASSWORD='unused', NEO4J_AUTH=('unused', 'unused'), create_indexes=lambda _: None,
                    load_tr_nodes=writer, load_impact_nodes=writer, create_impacts_spec=writer,
                    create_references_tr=writer, verify=verify, reference_identifier=lambda value: value,
                    create_has_tr_impact=lambda *a: int(failure != 'impact'),
                    create_target_release=lambda *a: int(failure != 'release'))
                if WG == 'RAN5':
                    env.update(json=json, TR_PATH='reports', IMPACT_PATH='impacts',
                        open=lambda path, **kw: io.StringIO(json.dumps(
                            [{'trNumber': '38.999', 'targetRelease': 'Rel-19'}] if path == 'reports' else [{}])))
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), env)
                if failure:
                    with self.assertRaises(RuntimeError):
                        env['main']()
                    tx.commit.assert_not_called()
                else:
                    env['main']()
                    tx.commit.assert_called_once_with()
                self.assertTrue(writers)
                self.assertTrue(all(db is tx for db in writers))
                driver.close.assert_called_once_with()

    def test_release_variant_gates_precede_commit_and_empty_scope_stops(self):
        source = SOURCE.with_name('02_load_tr_release_specs.py')
        node = next(n for n in ast.parse(source.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'main')
        with tempfile.TemporaryDirectory() as temp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temp)
            metadata = root / 'source.csv'
            metadata.write_text('spec,release,version,status\n38.999,Rel-19,19.0.0,Downloaded\n')
            for complete, release_links in ((False, 1), (True, 1), (True, 0), (True, 2)):
                with self.subTest(complete=complete, release_links=release_links):
                    tx = mock.MagicMock()
                    tx.__enter__.return_value = tx
                    tx.run.side_effect = [
                        SimpleNamespace(single=lambda: {'hub_linked': int(complete), 'rel_linked': 1}),
                        SimpleNamespace(single=lambda: {'variants': 1, 'in_release_of': int(complete), 'spec_in_release': release_links}),
                    ]
                    session = mock.MagicMock()
                    session.__enter__.return_value = session
                    session.begin_transaction.return_value = tx
                    driver = mock.MagicMock()
                    driver.__enter__.return_value = driver
                    driver.session.return_value = session
                    env = dict(REPORT_DIR=root, CSV_PATH=metadata, WG='RAN2', csv=csv, json=json,
                        ON_DISK_STATUSES={'Downloaded', 'Exists'}, NEO4J_URI='unused', NEO4J_USER='unused',
                        NEO4J_PASSWORD='unused', GraphDatabase=SimpleNamespace(driver=lambda *a, **kw: driver),
                        MERGE_VARIANT='merge', VERIFY_VARIANT='verify', snapshot=lambda _: {
                            'spec_hubs': 1, 'total_nodes': 1, 'spec_variants': 1})
                    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), env)
                    if complete and release_links in (0, 1):
                        env['main']()
                        tx.commit.assert_called_once_with()
                    else:
                        with self.assertRaises(RuntimeError):
                            env['main']()
                        tx.commit.assert_not_called()
            metadata.write_text('spec,release,version,status\n')
            with self.assertRaises(ValueError):
                env['main']()


if __name__ == '__main__':
    unittest.main()
