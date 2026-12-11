#!/usr/bin/env python3
"""test_embedding_preflight.py — embedding guards across current collection loaders.

Spec: docs/tsg/build/standards/extraction_policy.md.
Ontology: stable chunk identities and auxiliary collection synchronization.
Cycle: synthetic chunks → embedding preflight → mocked point mutations.
배경: 임베딩 실패 시 기존 컬렉션의 점을 보존하는 회귀를 검사한다.
사용: python3 -B -m unittest discover -s scripts/tsg/RAN/formal/common/phase-7 -p test_embedding_preflight.py
LLM 호출: 0건. Execute current production AST functions with synthetic encoders,
Qdrant responses, extraction mocks and temporary input files. Heavy module imports,
actual corpus, services and GPU timing stay outside this boundary.
"""
import argparse
import ast
import contextlib
from copy import deepcopy
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
SOURCE_DIR = PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-7"
NAMES = ("apply_p1_to_wg.py", "p1_1b_extract_ie_descriptions.py", "p1_1c_extract_capability_rows.py")


def source(name):
    return (SOURCE_DIR / name).read_text(encoding="utf-8")


def isolated(name, functions, namespace):
    tree = ast.parse(source(name))
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in functions]
    assert {n.name for n in nodes} == set(functions)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *nodes], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), name, "exec"), namespace)
    return namespace


class PreflightTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def environment(self, root, output="valid", *, unchanged=False, vector_by_text=None):
        tree = ast.parse(source(NAMES[0]))
        constants = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
                     if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                     and n.targets[0].id in ("CALL_BATCH", "ENCODE_BATCH")}
        events = []
        def embed(enc, texts, **kwargs):
            events.append("embed")
            if output == "error":
                raise RuntimeError("synthetic encoder failure")
            vectors = ([[float(i)] for i in range(len(texts))] if vector_by_text is None
                       else [vector_by_text[text] for text in texts])
            return vectors[:-1] if output == "short" else vectors + [[99.0]] if output == "long" else vectors
        client = Mock(spec_set=("collection_exists", "get_collection", "scroll", "count",
                                "delete_collection", "create_collection", "upsert",
                                "overwrite_payload", "delete", "close"))
        existing_id = int(hashlib.md5(b"synthetic-001").hexdigest()[:16], 16)
        existing = [types.SimpleNamespace(id=existing_id, payload={"text": "synthetic body" if unchanged else "old body"}),
                    types.SimpleNamespace(id=0, payload={"text": "synthetic stale point"})]
        responses = {
            "collection_exists": True,
            "get_collection": types.SimpleNamespace(config=types.SimpleNamespace(
                params=types.SimpleNamespace(vectors=types.SimpleNamespace(size=1)))),
            "scroll": (existing, None),
            "count": types.SimpleNamespace(count=2),
        }
        for method in ("collection_exists", "get_collection", "scroll", "count", "delete_collection",
                       "create_collection", "upsert", "overwrite_payload", "delete"):
            getattr(client, method).side_effect = lambda *a, _m=method, **kw: events.append(_m) or responses.get(_m)
        axis = types.SimpleNamespace(tree_path=Mock(return_value=root / "vectordb/parsed/ts/RAN2"),
                                     qdrant_collection=lambda wg, suffix: wg.lower() + "_" + suffix)
        ns = {"argparse": argparse, "json": json, "sys": sys, "Path": Path, "hashlib": hashlib,
              "PROJECT_ROOT": root, "axis": axis, "Counter": __import__("collections").Counter,
              "count_tokens": Mock(return_value=3),
              "time": types.SimpleNamespace(sleep=Mock()),
              "rested": Mock(side_effect=lambda fn, *a, **kw: fn(*a, **kw)),
              "embed_local": Mock(side_effect=embed), "local_encoder_for": Mock(return_value=types.SimpleNamespace(dim=1)),
              "require_local": Mock(return_value=types.SimpleNamespace(dim=1)),
              "QdrantClient": Mock(return_value=client), "QDRANT_TIMEOUT": 120,
              "VectorParams": lambda **kw: kw, "Distance": types.SimpleNamespace(COSINE="COSINE"),
              "PointStruct": lambda **kw: kw, "PointIdsList": lambda **kw: kw, "_with_retry": lambda fn, *a, **kw: fn(*a, **kw), **constants}
        isolated(NAMES[0], ("embed_all", "_duplicate_chunk_ids", "generate_point_id", "sync_collection", "reindex_main_collection"), ns)
        return ns, client, events

    def capability_boundary(self, root, chunk, ns, client, events, *, unchanged=False):
        """Mock corpus/bootstrap I/O, executing the actual reconciler and encoder guard.

        The synthetic one-dimensional unit vector keeps this a cardinality test;
        actual source-member reconstruction and 1,024-dimensional production
        vectors have separate source-row tests and whole-collection readback.
        """
        chunk.update(totalChunks=1, capability={"members": ["synthetic"]})
        key = str(ns["generate_point_id"](chunk["chunkId"]))
        old = deepcopy(chunk)
        if not unchanged:
            old["text"] = "old body"
        rows = {key: {"id": int(key), "payload": old, "vector": [1.0]}}
        digest = lambda value: hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
        ledger = root / "synthetic-ledger.json"
        ledger.write_text(json.dumps({"source": {"path": "synthetic.docx"},
            "initialPayloadPopulationSHA256": "initial", "records": [
                {"chunkId": chunk["chunkId"], "legacyPayloadSHA256": digest(old)}]}))
        def write_bytes(path, value):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        def upsert(*args, **kwargs):
            events.append("upsert")
            for point in kwargs["points"]:
                rows[str(point["id"])] = deepcopy(point)
        client.upsert.side_effect = upsert
        encoder = types.SimpleNamespace(dim=1, max_tokens=8192)
        ns["local_encoder_for"].return_value = encoder
        original_embed = ns["embed_local"].side_effect
        ns["embed_local"].side_effect = lambda enc, texts, **kw: [
            [value[0] + 1.0] for value in original_embed(enc, texts, **kw)]
        ns.update(ROOT=root, __file__=str(root / "reconcile_capability_source_rows.py"),
            ARTIFACT=root / "capability_rows.json", COLLECTION="ran2_ts_capabilities",
            native=types.SimpleNamespace(__file__=str(root / "native.py"),
                ledger_path=lambda _: ledger, native_chunks=Mock(return_value=[chunk]),
                point_id=ns["generate_point_id"], digest=digest,
                sha_bytes=lambda value: hashlib.sha256(value).hexdigest()),
            deepcopy=deepcopy, datetime=datetime, timezone=timezone, gzip=gzip, np=np,
            asdict=lambda value: vars(value), sha=lambda _: "synthetic-sha",
            atomic_bytes=write_bytes,
            atomic_json=lambda path, value: write_bytes(path, json.dumps(value).encode()),
            encoded=lambda value: json.dumps(value).encode(), assert_fence=Mock(),
            payload_digest=lambda _: "initial", snapshot=lambda _: deepcopy(rows),
            assert_snapshot=lambda actual, expected: self.assertEqual(actual, expected),
            desired_payload=lambda value, old=None: deepcopy(value),
            require_local=ns["local_encoder_for"],
            load_local_tokenizer=lambda _: lambda *a, **kw: {"input_ids": [0, 1, 2]},
            model_files=lambda _: {}, restore_owned=Mock(),
            models=types.SimpleNamespace(PointStruct=lambda **kw: kw))
        isolated("reconcile_capability_source_rows.py", ("reconcile",), ns)
        bootstrap = types.ModuleType("capability_source_bootstrap")
        bootstrap.prepare = Mock()
        reconciler = types.ModuleType("reconcile_capability_source_rows")
        reconciler.reconcile = ns["reconcile"]
        ns["native_chunks"] = Mock(return_value=[chunk])
        return {"capability_source_bootstrap": bootstrap,
                "reconcile_capability_source_rows": reconciler}

    def run_loader(self, tool, output="valid", dry_run=False, *, unchanged=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            chunk = {"chunkId": "synthetic-001", "text": "synthetic body", "tokenCount": 3}
            p = root / "vectordb/parsed/ts/RAN2/38.306/chunks.json"
            p.parent.mkdir(parents=True)
            p.write_text(json.dumps([chunk]))
            ns, client, events = self.environment(root, output, unchanged=unchanged)
            self.latest = (ns, client, events)
            if tool == "p12":
                with contextlib.redirect_stdout(io.StringIO()):
                    ns["reindex_main_collection"]("RAN2", dry_run)
            else:
                name = NAMES[1] if tool == "descriptions" else NAMES[2]
                ns.update(WG_SPECS={"RAN2": ("38.331",)},
                          spec_dir=lambda wg, spec: root / spec,
                          find_docx_parts=lambda path: [path / "synthetic.docx"],
                          extract_docx_text_with_tables=lambda path: ("synthetic table", [(0, 15)]),
                          extract_ie_descriptions=lambda *a: [{"body": "synthetic table"}],
                          count_tokens=lambda text: 3,
                          make_chunks=lambda *a: [chunk])
                isolated(name, ("main", "merge_overlap_rows") if tool == "capabilities" else ("main",), ns)
                argv = [name, "--wg", "RAN2"] + ([] if dry_run else ["--apply"])
                modules = (self.capability_boundary(root, chunk, ns, client, events,
                           unchanged=unchanged) if tool == "capabilities" else {})
                with patch.dict(sys.modules, modules), patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
                    ns["main"]()
            return ns, client, events

    def test_partial_input_preserves_unobserved_points(self):
        ns, client, events = self.environment(self.root)
        result = ns["sync_collection"](client, "synthetic", types.SimpleNamespace(dim=1),
            [{"chunkId": "synthetic-001", "text": "replacement"}])
        self.assertEqual(result["deleted"], 0)
        self.assertEqual(result["points"], 2)
        client.delete.assert_not_called()

    def test_selected_spec_replacement_removes_only_its_old_children(self):
        ns, client, events = self.environment(self.root)
        point_id = ns['generate_point_id']
        chunks = [dict(chunkId='38.413-current', specNumber='38.413', text='replacement',
                       specReleases=['Rel-19'], isLatest=True)]
        rows = {point_id('38.413-retired'): dict(text='old child', specNumber='38.413'),
                point_id('38.423-keep'): dict(text='other spec', specNumber='38.423')}
        preserved = deepcopy(rows[point_id('38.423-keep')])
        client.scroll.side_effect = lambda *a, **kw: ([types.SimpleNamespace(id=pid, payload=body)
                                                     for pid, body in rows.items()], None)
        def upsert(*args, **kwargs):
            events.append('upsert')
            rows.update({point['id']: point['payload'] for point in kwargs['points']})
        def delete(*args, **kwargs):
            events.append('delete')
            for pid in kwargs['points_selector']['points']:
                del rows[pid]
        client.upsert.side_effect = upsert
        client.delete.side_effect = delete
        client.count.side_effect = lambda *a, **kw: types.SimpleNamespace(count=len(rows))
        result = ns['sync_collection'](client, 'synthetic', types.SimpleNamespace(dim=1), chunks,
                                       replace_specs=['38.413'])
        self.assertEqual(result['deleted'], 1)
        self.assertEqual(result['points'], 2)
        self.assertEqual(rows[point_id('38.423-keep')], preserved)
        self.assertEqual(rows[point_id('38.413-current')]['specReleases'], ['Rel-19'])
        self.assertLess(events.index('embed'), events.index('upsert'))
        self.assertLess(events.index('upsert'), events.index('delete'))
        client.delete_collection.assert_not_called()
        client.create_collection.assert_not_called()

    def test_selected_spec_legacy_owner_and_incomplete_input_refuse_before_mutations(self):
        for chunks, selected in (([], ['38.413']),
                                  ([dict(chunkId='id', text='body', specNumber='38.423')], ['38.413']),
                                  ([dict(chunkId='id', text='body', specNumber='38.413')], ['38.413', '38.423']),
                                  ([dict(chunkId='id', text='body', specNumber='38.413')], ['38.413'])):
            with self.subTest(chunks=chunks, selected=selected):
                ns, client, events = self.environment(self.root)
                with self.assertRaises(ValueError):
                    ns['sync_collection'](client, 'synthetic', types.SimpleNamespace(dim=1), chunks,
                                          replace_specs=selected)
                for method in ('upsert', 'overwrite_payload', 'delete', 'delete_collection', 'create_collection'):
                    getattr(client, method).assert_not_called()
                ns['embed_local'].assert_not_called()

    def test_selected_spec_cross_owner_id_collision_refuses_before_tokenization_or_writes(self):
        for owner in ('38.423', None, '', ' ', 17):
            for same_text in (False, True):
                with self.subTest(owner=owner, same_text=same_text):
                    ns, client, _ = self.environment(self.root)
                    chunk = dict(chunkId='38.413-current', specNumber='38.413', text='replacement')
                    existing = types.SimpleNamespace(id=ns['generate_point_id'](chunk['chunkId']),
                        payload=dict(specNumber=owner, text='replacement' if same_text else 'other spec body'))
                    client.scroll.side_effect = lambda *a, **kw: ([existing], None)
                    with self.assertRaisesRegex(ValueError, 'specNumber'):
                        ns['sync_collection'](client, 'synthetic', types.SimpleNamespace(dim=1),
                                              [chunk], replace_specs=['38.413'])
                    for method in ('upsert', 'overwrite_payload', 'delete', 'delete_collection', 'create_collection'):
                        getattr(client, method).assert_not_called()
                    ns['embed_local'].assert_not_called()
                    ns['count_tokens'].assert_not_called()

    def test_same_dimension_different_model_or_revision_fails_before_collection_access(self):
        from dataclasses import replace
        sys.path.insert(0, str(PROJECT_ROOT / 'scripts/common'))
        from common.embedding_registry import Encoder
        canonical = Encoder('fixture', 'local', 'fixture/model', 1, 32, 'a' * 40)
        for changed in (replace(canonical, model='fixture/other'),
                        replace(canonical, revision='b' * 40),
                        replace(canonical, max_tokens=64)):
            ns, client, events = self.environment(self.root)
            ns['require_local'].return_value = canonical
            with self.subTest(encoder=changed), self.assertRaisesRegex(ValueError, 'encoder'):
                ns['sync_collection'](client, 'synthetic', changed,
                                      [{'chunkId': 'synthetic-001', 'text': 'synthetic body'}])
            self.assertEqual(events, [])
            ns['embed_local'].assert_not_called()

    def test_missing_expected_description_spec_fails_before_client(self):
        ns, client, _ = self.environment(self.root)
        ns.update(WG_SPECS={"RAN2": ("missing",)}, spec_dir=lambda *a: self.root,
                  find_docx_parts=lambda *a: [])
        isolated(NAMES[1], ("main",), ns)
        with patch.object(sys, "argv", [NAMES[1], "--wg", "RAN2", "--apply"]):
            with self.assertRaisesRegex(RuntimeError, "expected description"):
                ns["main"]()
        ns["QdrantClient"].assert_not_called()

    def test_embed_count_and_order(self):
        vector_by_text = {}
        ns, _, _ = self.environment(self.root, vector_by_text=vector_by_text)
        texts = [f"synthetic-text-{i}" for i in range(ns["CALL_BATCH"] + 1)]
        vector_by_text.update({text: [float(i)] for i, text in enumerate(texts)})
        vectors = ns["embed_all"](object(), texts)
        self.assertEqual(len(vectors), len(texts))
        self.assertEqual(vectors, [[float(i)] for i in range(len(texts))])
        self.assertEqual(ns["embed_local"].call_count, 2)
        self.assertEqual(ns["embed_local"].call_args.kwargs, {"batch_size": ns["ENCODE_BATCH"]})
        self.assertEqual(ns["rested"].call_count, 2)
        self.assertEqual([call.args[2] for call in ns["rested"].call_args_list],
                         [texts[:ns["CALL_BATCH"]], texts[ns["CALL_BATCH"]:]])
        ns["time"].sleep.assert_not_called()

    def test_short_embedding_batch_rejected(self):
        ns, _, _ = self.environment(self.root, "short")
        with self.assertRaisesRegex(RuntimeError, "1.*0"):
            ns["embed_all"](object(), ["one"])

    def test_long_embedding_batch_rejected(self):
        ns, _, _ = self.environment(self.root, "long")
        with self.assertRaisesRegex(RuntimeError, "1.*2"):
            ns["embed_all"](object(), ["one"])

    def test_empty_embedding_input(self):
        ns, _, events = self.environment(self.root)
        self.assertEqual(ns["embed_all"](object(), []), [])
        self.assertEqual(events, [])

    def test_batch_count_errors_cannot_cancel_each_other(self):
        ns, _, _ = self.environment(self.root)
        size = ns["CALL_BATCH"]
        ns["embed_local"].side_effect = [[[0.0]] * (size - 1), [[1.0], [2.0]]]
        with self.assertRaises(RuntimeError):
            ns["embed_all"](object(), ["text"] * (size + 1))

    def test_all_loader_encoder_errors_precede_existing_point_mutations(self):
        for tool in ("p12", "descriptions", "capabilities"):
            with self.subTest(tool=tool):
                with self.assertRaisesRegex(RuntimeError, "synthetic encoder failure"):
                    self.run_loader(tool, "error")
                ns, client, events = self.latest
                for method in ("delete_collection", "create_collection", "upsert", "overwrite_payload", "delete"):
                    getattr(client, method).assert_not_called()

    def test_all_loader_short_vectors_precede_existing_point_mutations(self):
        for tool in ("p12", "descriptions", "capabilities"):
            with self.subTest(tool=tool):
                with self.assertRaises(RuntimeError):
                    self.run_loader(tool, "short")
                ns, client, events = self.latest
                for method in ("delete_collection", "create_collection", "upsert", "overwrite_payload", "delete"):
                    getattr(client, method).assert_not_called()

    def test_all_loader_valid_payloads_and_preparation_order(self):
        for tool in ("p12", "descriptions", "capabilities"):
            with self.subTest(tool=tool):
                ns, client, events = self.run_loader(tool)
                self.assertLess(events.index("embed"), events.index("upsert"))
                self.assertNotIn("delete", events)
                client.delete_collection.assert_not_called()
                client.create_collection.assert_not_called()
                client.delete.assert_not_called()
                self.assertEqual(client.upsert.call_args.kwargs["points"][0]["payload"]["chunkId"], "synthetic-001")
                self.assertEqual(client.upsert.call_args.kwargs["points"][0]["vector"],
                                 [1.0] if tool == "capabilities" else [0.0])
                self.assertEqual(client.upsert.call_args.kwargs["points"][0]["id"], ns["generate_point_id"]("synthetic-001"))

    def test_all_loader_dry_runs_avoid_embedding_and_client(self):
        for tool in ("p12", "descriptions", "capabilities"):
            with self.subTest(tool=tool):
                ns, client, events = self.run_loader(tool, dry_run=True)
                ns["QdrantClient"].assert_not_called()
                ns["embed_local"].assert_not_called()
                self.assertEqual(events, [])

    def test_all_loader_long_vectors_precede_existing_point_mutations(self):
        for tool in ("p12", "descriptions", "capabilities"):
            with self.subTest(tool=tool):
                with self.assertRaisesRegex(RuntimeError, "1.*2"):
                    self.run_loader(tool, "long")
                _, client, _ = self.latest
                for method in ("delete_collection", "create_collection", "upsert", "overwrite_payload", "delete"):
                    getattr(client, method).assert_not_called()

    def test_all_loader_unchanged_points_refresh_payload_before_stale_deletion(self):
        for tool in ("p12", "descriptions", "capabilities"):
            with self.subTest(tool=tool):
                ns, client, events = self.run_loader(tool, unchanged=True)
                ns["embed_local"].assert_not_called()
                ns["local_encoder_for"].assert_called_once()
                client.upsert.assert_not_called()
                payload = {"chunkId": "synthetic-001", "text": "synthetic body", "tokenCount": 3}
                if tool == "capabilities":
                    # The native reconciler validates the whole current payload;
                    # an exact existing payload needs no redundant mutation.
                    client.overwrite_payload.assert_not_called()
                else:
                    client.overwrite_payload.assert_called_once_with(
                        {"p12": "ran2_ts_sections_p12", "descriptions": "ran2_ts_ie_descriptions"}[tool],
                        payload=payload,
                        points=[ns["generate_point_id"]("synthetic-001")])
                self.assertNotIn("delete", events)
                client.delete_collection.assert_not_called()
                client.create_collection.assert_not_called()


    def test_description_main_closes_owned_client_on_encoder_sync_and_normal_paths(self):
        for stage in ("encoder_error", "sync_error", "sync_interrupt", "normal"):
            with self.subTest(stage=stage):
                events = []
                failure = (KeyboardInterrupt("synthetic sync interrupt") if stage == "sync_interrupt"
                           else RuntimeError("synthetic " + stage)) if stage != "normal" else None
                client = types.SimpleNamespace(close=Mock(side_effect=lambda: events.append("close")))
                encoder = object()
                chunk = {"chunkId": "synthetic-001", "text": "synthetic body", "tokenCount": 3}
                def make_client(**kwargs):
                    events.append("client")
                    self.assertEqual(kwargs, dict(url="http://synthetic-qdrant:16333", timeout=120))
                    return client
                def get_encoder(collection):
                    events.append("encoder")
                    self.assertEqual(collection, "ran2_ts_ie_descriptions")
                    if stage == "encoder_error":
                        raise failure
                    return encoder
                def sync(actual_client, collection, actual_encoder, chunks):
                    events.append("sync")
                    self.assertIs(actual_client, client)
                    self.assertIs(actual_encoder, encoder)
                    self.assertEqual(collection, "ran2_ts_ie_descriptions")
                    self.assertEqual(chunks, [chunk])
                    if stage in ("sync_error", "sync_interrupt"):
                        raise failure
                    return {"points": 1}
                ns = dict(argparse=argparse, WG_SPECS={"RAN2": ("38.331",)},
                          spec_dir=lambda *a: Path("synthetic"),
                          find_docx_parts=lambda path: [path / "synthetic.docx"],
                          extract_docx_text_with_tables=lambda path: ("synthetic table", [(0, 15)]),
                          extract_ie_descriptions=lambda *a: [{"body": "synthetic table"}],
                          count_tokens=lambda text: 3, make_chunks=lambda *a: [chunk],
                          axis=types.SimpleNamespace(qdrant_collection=lambda wg, suffix: wg.lower() + "_" + suffix),
                          QdrantClient=make_client, QDRANT_TIMEOUT=120,
                          local_encoder_for=get_encoder, sync_collection=sync)
                isolated(NAMES[1], ("main",), ns)
                output = io.StringIO()
                caught = None
                with patch.dict(os.environ, {"QDRANT_URL": "http://synthetic-qdrant:16333"}), \
                     patch.object(sys, "argv", [NAMES[1], "--wg", "RAN2", "--apply"]), contextlib.redirect_stdout(output):
                    try:
                        ns["main"]()
                    except BaseException as error:
                        caught = error
                self.assertIs(caught, failure)
                client.close.assert_called_once_with()
                self.assertEqual(events, ["client", "encoder"] + ([] if stage == "encoder_error" else ["sync"]) + ["close"])
                if stage == "normal":
                    self.assertIn("적재 완료: 1 description chunks → ran2_ts_ie_descriptions", output.getvalue())


class MainTSLoaderBatchTests(unittest.TestCase):
    def production_batch(self, wg):
        path = PROJECT_ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-7/qdrant/01_load_qdrant.py"
        tree = ast.parse(path.read_text())
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "process_batch")
        ns = {"PointStruct": lambda **kw: kw, "count_tokens": Mock(return_value=39),
              "generate_point_id": lambda cid: int(hashlib.md5(cid.encode()).hexdigest()[:16], 16)}
        module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), node], type_ignores=[])
        exec(compile(ast.fix_missing_locations(module), str(path), "exec"), ns)
        return ns

    def chunk(self):
        return dict(chunkId="fixture-001", sectionId="fixture", specNumber="38.331",
                    sectionNumber="5", sectionTitle="test", level=1, chunkIndex=1,
                    totalChunks=1, text="n512<sup>1</sup>; P<sub>CMAX</sub> 23 dBm",
                    isAnnex=False, hasTables=True, hasFigures=False, chunkType="body")

    def test_all_five_main_loaders_measure_the_actual_stored_body(self):
        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            with self.subTest(wg=wg):
                ns = self.production_batch(wg)
                chunk = self.chunk()
                encoder = Mock()
                encoder.embed_texts.return_value = [[1.0, 0.0]]
                points, failed = ns["process_batch"](encoder, [chunk["text"]], [chunk])
                self.assertEqual(failed, 0)
                self.assertEqual(points[0]["payload"]["text"], chunk["text"])
                self.assertEqual(points[0]["payload"]["tokenCount"], 39)
                self.assertEqual(points[0]["id"], ns["generate_point_id"](chunk["chunkId"]))
                ns["count_tokens"].assert_called_once_with(chunk["text"])

    def test_missing_embedding_and_cardinality_errors_cannot_create_points(self):
        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            with self.subTest(wg=wg):
                ns, chunk, encoder = self.production_batch(wg), self.chunk(), Mock()
                encoder.embed_texts.return_value = [None]
                self.assertEqual(ns["process_batch"](encoder, [chunk["text"]], [chunk]), ([], 1))
                ns["count_tokens"].assert_not_called()
                with self.assertRaises(ValueError):
                    ns["process_batch"](encoder, [], [chunk])
                encoder.embed_texts.return_value = []
                with self.assertRaises(ValueError):
                    ns["process_batch"](encoder, [chunk["text"]], [chunk])


if __name__ == "__main__":
    unittest.main(verbosity=2)
