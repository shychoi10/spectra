#!/usr/bin/env python3
"""test_ts_scope_restore.py — 여러 TS 스코프의 실패 복원을 격리 검증한다.

Spec: Phase-11 TS-1 삭제 전 사본 복원 계약.
Ontology: 기존 Section과 REFERENCES_SECTION 관계를 그대로 복원한다.
Cycle: 합성 사본 → 실제 복원 함수 → 교차 스코프 관계 검사.
배경: 여러 규격을 함께 삭제한 뒤에도 양 끝점의 새 ID가 공유되어야 한다.
사용: python3 -B scripts/tsg/RAN/formal/common/phase-11/test_ts_scope_restore.py
LLM 호출·DB·모델·네트워크: 없음. AST 함수와 메모리 트랜잭션만 사용한다.
"""
import ast
import contextlib
import copy
import io
import logging
from pathlib import Path
import unittest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())


class Rows(list):
    def single(self):
        return self[0]


class Graph:
    def __init__(self):
        self.nodes = {}
        self.rels = []
        self.serial = 0
        self.fail_edges = False

    def session(self):
        return Session(self)


class Session:
    def __init__(self, graph):
        self.graph = graph

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def begin_transaction(self):
        return Transaction(self.graph)


class Transaction:
    def __init__(self, graph):
        self.original = graph
        self.graph = copy.deepcopy(graph)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def commit(self):
        self.original.__dict__.update(self.graph.__dict__)

    def run(self, query, **params):
        graph = self.graph
        if "STARTS WITH $prefix" in query:
            removed = {eid for eid, node in graph.nodes.items()
                       if any(isinstance(v, str) and v.startswith(params["prefix"])
                              for v in node["props"].values())}
            graph.nodes = {eid: node for eid, node in graph.nodes.items() if eid not in removed}
            graph.rels = [r for r in graph.rels if r["src"] not in removed and r["dst"] not in removed]
            return Rows()
        if "RETURN b.eid AS old_eid" in query:
            rows = Rows()
            for item in params["batch"]:
                graph.serial += 1
                eid = f"new{graph.serial}"
                graph.nodes[eid] = {"labels": ["Section"], "props": item["props"]}
                rows.append({"old_eid": item["eid"], "new_eid": eid})
            return rows
        if "RETURN count(r) AS n" in query:
            if graph.fail_edges:
                raise RuntimeError("synthetic relationship write failure")
            count = 0
            for item in params["batch"]:
                if all(item[key] in graph.nodes for key in ("src", "dst")):
                    graph.rels.append(item)
                    count += 1
            return Rows([{"n": count}])
        raise AssertionError(query)


def functions(wg):
    path = ROOT / f"scripts/tsg/RAN/formal/RAN{wg}/phase-11/tasks/ts_kg.py"
    names = {"_cy_name", "restore_ts_scopes", "restore_ts_scope", "restore_deleted_scopes"}
    nodes = [node for node in ast.parse(path.read_text()).body
             if isinstance(node, ast.FunctionDef) and node.name in names]
    env = {"delete_ts_from_kg": lambda *args, **kwargs: None,
           "SCOPE_ID_KEYS": {"Section": "sectionId"}, "logger": logging.getLogger("restore-test")}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
    return env


def snapshots(duplicate=False):
    a = {"eid": "oldA", "labels": ["Section"], "props": {"sectionId": "A-Rel-19-1"}}
    b = {"eid": "oldB", "labels": ["Section"], "props": {"sectionId": "B-Rel-19-1"}}
    edge = {"rid": "r1", "type": "REFERENCES_SECTION", "src": "oldA", "dst": "oldB",
            "src_labels": ["Section"], "dst_labels": ["Section"], "props": {}}
    return {"A": {"nodes": [a], "rels": [edge]},
            "B": {"nodes": [b], "rels": [edge] if duplicate else []}}


class RestoreTests(unittest.TestCase):
    def test_cross_scope_and_duplicate_snapshots(self):
        for wg in range(1, 6):
            for duplicate in (False, True):
                with self.subTest(wg=wg, duplicate=duplicate), contextlib.redirect_stdout(io.StringIO()):
                    graph, metrics = Graph(), {}
                    functions(wg)["restore_deleted_scopes"](
                        graph, snapshots(duplicate), {s: {"release": "Rel-19"} for s in ("A", "B")},
                        metrics, "synthetic failure")
                    self.assertEqual(len(graph.nodes), 2)
                    self.assertEqual(len(graph.rels), 1)
                    self.assertEqual(sum(v["rels_unmatched"] for v in metrics["kg_restored_scopes"].values()), 0)

    def test_parallel_relationships_remain_distinct(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg):
                snaps = snapshots()
                edge = dict(snaps["A"]["rels"][0], rid="r2")
                snaps["A"]["rels"].append(edge)
                graph = Graph()
                functions(wg)["restore_ts_scopes"](graph.session(), {s: ("Rel-19", v) for s, v in snaps.items()})
                self.assertEqual(len(graph.rels), 2)

    def test_external_endpoint_and_transaction_failure(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg):
                graph = Graph()
                snaps = snapshots()
                graph.nodes["oldB"] = snaps["B"]["nodes"][0]
                result = functions(wg)["restore_ts_scope"](graph.session(), "A", "Rel-19", snaps["A"])
                self.assertEqual(result, {"nodes": 1, "rels": 1, "rels_unmatched": 0})
                graph = Graph()
                graph.fail_edges = True
                with self.assertRaises(RuntimeError):
                    functions(wg)["restore_ts_scopes"](graph.session(), {s: ("Rel-19", v) for s, v in snaps.items()})
                self.assertEqual(graph.nodes, {})
                self.assertEqual(graph.rels, [])


if __name__ == "__main__":
    unittest.main()
