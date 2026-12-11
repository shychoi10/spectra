#!/usr/bin/env python3
"""Bounded local encoder registration and isolated Qdrant migration contracts.

Spec: docs/common/process/internal_embedding_guide.md
Cycle: explicit profile → source retained → new vectors → declared-model query.
LLM calls: none. The in-memory Qdrant and synthetic encoders use no network/GPU.
"""
from __future__ import annotations

import copy
from dataclasses import asdict
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch

from qdrant_client import QdrantClient, models

import manage_embeddings as manager
from common import embedding_registry as registry
from common.axis import tree_path


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "profile.json"
        self.config = {"encoders": {"tiny": {"model": "fixture/model", "revision": "a" * 40,
                                            "dim": 3, "max_tokens": 32}},
                       "collections": {"shadow": "tiny"}}

    def tearDown(self):
        self.tmp.cleanup()

    def load(self, value, encoders=None, collections=None):
        self.path.write_text(json.dumps(value))
        encoders = {} if encoders is None else encoders
        collections = {} if collections is None else collections
        registry.load_registry_config(self.path, encoders=encoders, collections=collections)
        return encoders, collections

    def test_additive_pinned_local_profile(self):
        encoders, collections = self.load(self.config)
        self.assertEqual(encoders["tiny"].provider, "local")
        self.assertEqual(collections, {"shadow": "tiny"})
        self.assertEqual(registry.encoder_for("ran2_ts_sections").dim, 1024)

    def test_prefix_adapter_is_part_of_the_recorded_encoder_contract(self):
        adapter = {"type": "text_prefix", "document_prefix": "passage: ", "query_prefix": "query: "}
        self.config["encoders"]["tiny"]["adapter"] = adapter
        encoders, _ = self.load(self.config)
        self.assertEqual(asdict(encoders["tiny"])["adapter"], adapter)
        before = manager.digest(asdict(encoders["tiny"]))
        self.config["encoders"]["tiny"]["adapter"]["query_prefix"] = "question: "
        changed, _ = self.load(self.config)
        self.assertNotEqual(manager.digest(asdict(changed["tiny"])), before)

    def test_unsupported_or_malformed_adapters_fail_atomically(self):
        valid = {"type": "text_prefix", "document_prefix": "passage: ", "query_prefix": "query: "}
        cases = [None, {**valid, "type": "remote"}, {**valid, "pooling": "special"},
                 {"type": "text_prefix", "document_prefix": "passage: "},
                 {**valid, "query_prefix": ""}, {**valid, "query_prefix": "query:\n"},
                 {**valid, "query_prefix": 1}, {**valid, "query_prefix": "x" * 257}]
        for adapter in cases:
            config = copy.deepcopy(self.config)
            config["encoders"]["tiny"]["adapter"] = adapter
            encoders, collections = {}, {}
            with self.subTest(adapter=adapter), self.assertRaises(ValueError):
                self.load(config, encoders, collections)
            self.assertEqual((encoders, collections), ({}, {}))

    def test_model_processing_options_require_an_implemented_contract(self):
        for option in ("trust_remote_code", "pooling", "sparse", "prompt_name"):
            config = copy.deepcopy(self.config)
            config["encoders"]["tiny"][option] = True
            with self.subTest(option=option), self.assertRaisesRegex(ValueError, "invalid encoder fields"):
                self.load(config)

    def test_existing_declarations_are_immutable_and_failure_is_atomic(self):
        for kind, existing in (("encoders", {"tiny": object()}),
                               ("collections", {"shadow": "old"})):
            encoders = existing if kind == "encoders" else {}
            collections = existing if kind == "collections" else {}
            before = (dict(encoders), dict(collections))
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "immutable"):
                self.load(self.config, encoders, collections)
            self.assertEqual((encoders, collections), before)

    def test_malformed_profiles_fail_before_mutation(self):
        cases = [("revision", "main"), ("dim", True), ("dim", 3.0), ("dim", 0),
                 ("max_tokens", -1), ("model", "https://api.example/embed"),
                 ("model", "../.."), ("model", "./model"), ("model", "owner/."),
                 ("model", "owner/repo..x"), ("model", "owner/repo.git")]
        for field, value in cases:
            config = copy.deepcopy(self.config)
            config["encoders"]["tiny"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.load(config)
        config = copy.deepcopy(self.config)
        config["collections"]["shadow"] = "unknown"
        with self.assertRaisesRegex(ValueError, "requires an encoder"):
            self.load(config)

    def test_real_ts_loader_and_search_client_select_registered_collection(self):
        encoder = registry.Encoder("tiny", "local", "fixture/model", 3, 32, "a" * 40)
        for wg in ("RAN1", "RAN2"):
            with self.subTest(wg=wg), patch.dict(registry.ENCODERS, tiny=encoder), \
                    patch.dict(registry.COLLECTION_ENCODER, shadow="tiny"):
                for role, relative in (("loader", "qdrant/01_load_qdrant.py"),
                                       ("search", "validation/01_validate_search.py")):
                    path = tree_path("scripts", wg=wg, phase=7) / relative
                    name = f"_embedding_fixture_{wg}_{role}"
                    spec = importlib.util.spec_from_file_location(name, path)
                    module = importlib.util.module_from_spec(spec)
                    sys.modules[name] = module
                    try:
                        spec.loader.exec_module(module)
                        config = module.Config(collection_name="shadow")
                        if role == "loader":
                            self.assertEqual(config.embedding_dim, 3)
                            self.assertEqual(config.embedding_model, "fixture/model")
                        else:
                            with patch.object(module, "local_encoder_for", return_value=encoder), \
                                    patch.object(module, "QdrantClient"):
                                client = module.SearchClient(config)
                            self.assertEqual(client.encoder, encoder)
                            self.assertEqual(client.config.collection_name, "shadow")
                    finally:
                        sys.modules.pop(name, None)


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.client = QdrantClient(":memory:")
        self.client.create_collection("source", vectors_config=models.VectorParams(
            size=2, distance=models.Distance.COSINE))
        self.client.upsert("source", points=[models.PointStruct(
            id=i, vector=[1., 0.], payload={"text": text, "chunkId": f"cid-{i}", "specNumber": "38.331"})
            for i, text in enumerate(("radio mobility", "channel coding", "meeting decision"), 1)])
        self.encoder = registry.Encoder("tiny", "local", "fixture/model", 3, 32, "a" * 40)
        self.patch_enc = patch.dict(registry.ENCODERS, tiny=self.encoder)
        self.patch_coll = patch.dict(registry.COLLECTION_ENCODER, shadow="tiny")
        self.patch_enc.start()
        self.patch_coll.start()
        self.before = manager.population(self.client, "source", 3)

    def tearDown(self):
        self.patch_coll.stop()
        self.patch_enc.stop()
        self.client.close()

    @staticmethod
    def embed(encoder, texts, batch_size):
        return [[float(i == j) for j in range(3)] for i, _ in enumerate(texts)]

    def migrate(self, **kwargs):
        params = dict(maximum=3, execute=True, text_field="text", embed=self.embed)
        params.update(kwargs)
        return manager.migrate(self.client, "source", "shadow", **params)

    def test_dry_run_reads_without_creating_target_or_loading_model(self):
        with patch.object(registry, "load_local_encoder") as loader:
            result = self.migrate(execute=False)
        self.assertEqual(result["state"], "planned")
        self.assertFalse(self.client.collection_exists("shadow"))
        loader.assert_not_called()

    def test_dimension_migration_preserves_ids_payload_source_and_query_route(self):
        result = self.migrate()
        self.assertEqual(result["state"], "verified")
        self.assertEqual(manager.population(self.client, "source", 3), self.before)
        self.assertEqual(self.client.get_collection("shadow").config.params.vectors.size, 3)
        with patch.object(registry, "embed_query_local", return_value=[1., 0., 0.]) as embed:
            found = manager.query(self.client, "shadow", "radio", 1)
        embed.assert_called_once_with("shadow", "radio")
        self.assertEqual(found["encoder"]["key"], "tiny")
        self.assertEqual(found["points"][0]["id"], 1)
        self.assertEqual(found["points"][0]["payload"]["chunkId"], "cid-1")

    def test_bounds_existing_target_and_input_missing_fail_without_write(self):
        with self.assertRaisesRegex(ValueError, "explicit bound"):
            self.migrate(maximum=2)
        with self.assertRaisesRegex(ValueError, "nonempty"):
            self.migrate(text_field="missing")
        self.migrate()
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.migrate()
        self.assertEqual(manager.population(self.client, "source", 3), self.before)

    def test_empty_scroll_page_with_continuation_is_rejected_before_write(self):
        for offset in (0, 1, 'synthetic-offset'):
            with self.subTest(offset=offset), \
                    patch.object(self.client, 'scroll', side_effect=[
                        ([], offset), ([], offset), RuntimeError('bounded test stop')]) as scroll, \
                    self.assertRaisesRegex(ValueError, 'empty scroll page'):
                self.migrate()
            self.assertEqual(scroll.call_count, 1)
            self.assertFalse(self.client.collection_exists('shadow'))

    def test_canonical_input_identity_contract(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "inputs.jsonl"
            path.write_text('\n'.join(json.dumps({"id": row["id"], "text": "Title: " + row["payload"]["text"]})
                                      for row in self.before))
            texts = manager.input_texts(self.before, inputs=path)
            self.assertTrue(all(text.startswith("Title: ") for text in texts))
            result = self.migrate(text_field=None, inputs=path)
            self.assertEqual(result["inputs_sha256"], manager.digest(texts))
            path.write_text('{"id":1,"text":"one"}\n')
            with self.assertRaisesRegex(ValueError, "exactly match"):
                manager.input_texts(self.before, inputs=path)

    def test_bad_vectors_fail_before_target_creation(self):
        for vector in ([float("nan")] * 3, [0.] * 3, [1., 0.]):
            with self.subTest(vector=vector), self.assertRaisesRegex(ValueError, "invalid vector"):
                self.migrate(embed=lambda *args, **kwargs: [vector] * 3)
            self.assertFalse(self.client.collection_exists("shadow"))

    def test_token_loss_is_rejected_before_target_creation(self):
        with patch.object(manager, "model_manifest", return_value={"files_sha256": "fixture"}), \
                patch.object(registry, "truncate_to_encoder_budget", return_value=(["cut"] * 3, 1)), \
                self.assertRaisesRegex(ValueError, "re-chunk"):
            self.migrate(embed=None)
        self.assertFalse(self.client.collection_exists("shadow"))

    def test_real_embedding_path_applies_prefixes_to_migration_and_query(self):
        encoder = self.prefix_encoder()
        model = FakePrefixModel()
        with patch.object(registry, "load_local_encoder", return_value=model), \
                patch.object(manager, "model_manifest", return_value={"files_sha256": "fixture"}):
            result = self.migrate(embed=None)
            found = manager.query(self.client, "shadow", "radio", 1)
        self.assertEqual(result["state"], "verified")
        self.assertEqual(result["encoder_sha256"], manager.digest(asdict(encoder)))
        self.assertEqual(found["encoder_sha256"], result["encoder_sha256"])
        self.assertEqual(found["points"][0]["id"], 1)
        self.assertEqual(model.inputs, ["passage: radio mobility", "passage: channel coding",
                                        "passage: meeting decision", "query: radio"])
        self.assertEqual(manager.population(self.client, "source", 3), self.before)

    def test_prefix_overflow_is_rejected_before_shadow_creation(self):
        self.prefix_encoder(budget=23)
        model = FakePrefixModel()
        with patch.object(registry, "load_local_encoder", return_value=model), \
                patch.object(manager, "model_manifest", return_value={"files_sha256": "fixture"}), \
                self.assertRaisesRegex(ValueError, "re-chunk"):
            self.migrate(embed=None)
        self.assertEqual(model.inputs, [])
        self.assertFalse(self.client.collection_exists("shadow"))

    def test_sparse_source_is_rejected_without_creating_shadow(self):
        info = self.client.get_collection("source")
        info.config.params.sparse_vectors = {"terms": models.SparseVectorParams()}
        with patch.object(self.client, "get_collection", return_value=info), \
                self.assertRaisesRegex(ValueError, "sparse/hybrid"):
            self.migrate()
        self.assertFalse(self.client.collection_exists("shadow"))

    def test_sparse_only_source_is_rejected_without_loading_or_creating_shadow(self):
        info = self.client.get_collection("source")
        info.config.params.vectors = None
        info.config.params.sparse_vectors = {"terms": models.SparseVectorParams()}
        with patch.object(self.client, "get_collection", return_value=info), \
                patch.object(registry, "load_local_encoder") as loader, \
                self.assertRaisesRegex(ValueError, "single dense cosine"):
            self.migrate()
        loader.assert_not_called()
        self.assertFalse(self.client.collection_exists("shadow"))

    def test_sparse_only_query_is_rejected_before_encoding(self):
        info = self.client.get_collection("source")
        info.config.params.vectors = None
        with patch.object(self.client, "get_collection", return_value=info), \
                patch.object(registry, "embed_query_local") as embed, \
                self.assertRaisesRegex(ValueError, "geometry"):
            manager.query(self.client, "shadow", "radio", 1)
        embed.assert_not_called()

    def test_manifest_measures_the_same_snapshot_resolver_as_the_loaders(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory)
            (snapshot / "config.json").write_text("{}", encoding="utf-8")
            with patch.object(registry, "local_snapshot_path", return_value=str(snapshot)) as resolve:
                manifest = manager.model_manifest(self.encoder)
            resolve.assert_called_once_with(self.encoder)
        self.assertEqual(manifest["repo"], self.encoder.model)
        self.assertEqual(manifest["revision"], self.encoder.revision)
        self.assertEqual(manifest["total_bytes"], 2)
        self.assertEqual(manifest["files"][0]["path"], "config.json")
        self.assertEqual(manifest["files_sha256"], manager.digest(manifest["files"]))

    def test_probe_checks_document_and_query_processing(self):
        encoder = self.prefix_encoder(budget=64)
        model = FakePrefixModel()
        with patch.object(registry, "load_local_encoder", return_value=model), \
                patch.object(manager, "model_manifest", return_value={"files_sha256": "fixture"}):
            result = manager.probe("shadow")
        self.assertEqual(result["encoder_sha256"], manager.digest(asdict(encoder)))
        self.assertEqual(result["dimension"], 3)
        self.assertEqual(result["query_dimension"], 3)
        self.assertEqual(model.inputs, ["passage: Local encoder readiness check.",
                                       "query: Local encoder readiness check."])

    def prefix_encoder(self, budget=64):
        adapter = registry.TextPrefixAdapter("text_prefix", "passage: ", "query: ")
        encoder = registry.Encoder("tiny", "local", "fixture/model", 3, budget, "a" * 40, adapter)
        registry.ENCODERS["tiny"] = encoder
        return encoder


    def test_batches_bound_remote_reads_and_encoder_calls_without_population_list(self):
        calls = []

        def encode(encoder, texts, batch_size):
            calls.append(list(texts))
            return [[1., 0., 0.] for _ in texts]

        with patch.object(manager, "population", side_effect=AssertionError("unbounded list")), \
                patch.object(self.client, "scroll", wraps=self.client.scroll) as scroll:
            result = self.migrate(batch_size=2, embed=encode)
        self.assertEqual([len(texts) for texts in calls], [2, 1])
        self.assertTrue(all(call.kwargs['limit'] <= 2 for call in scroll.call_args_list))
        self.assertEqual(result['source_sha256'], manager.digest(self.before))
        self.assertEqual(result['temporary_storage'], 'disk')

    def test_invalid_last_batch_leaves_no_target_and_cleans_spool(self):
        calls = []

        def encode(encoder, texts, batch_size):
            calls.append(len(texts))
            return [[1., 0., 0.] if len(calls) == 1 else [0., 0., 0.] for _ in texts]

        factory = tempfile.TemporaryDirectory
        with factory() as parent:
            with patch.object(manager.tempfile, 'TemporaryDirectory',
                              side_effect=lambda **kw: factory(dir=parent, **kw)), \
                    self.assertRaisesRegex(ValueError, 'invalid vector'):
                self.migrate(batch_size=2, embed=encode)
            self.assertEqual(list(Path(parent).iterdir()), [])
        self.assertEqual(calls, [2, 1])
        self.assertFalse(self.client.collection_exists('shadow'))
        self.assertEqual(manager.population(self.client, 'source', 3), self.before)

    def test_copy_failure_preserves_source_and_named_shadow_and_cleans_spool(self):
        factory = tempfile.TemporaryDirectory
        original_upsert = self.client.upsert
        for failure in (OSError('fixture copy failure'), KeyboardInterrupt()):
            calls = []

            def copy_batch(collection, *, points, **kwargs):
                self.assertEqual(collection, 'shadow')
                calls.append(len(points))
                if len(calls) == 2:
                    raise failure
                return original_upsert(collection, points=points, **kwargs)

            with self.subTest(error=type(failure).__name__), factory() as parent:
                with patch.object(manager.tempfile, 'TemporaryDirectory',
                                  side_effect=lambda **kw: factory(dir=parent, **kw)), \
                        patch.object(self.client, 'upsert', side_effect=copy_batch), \
                        self.assertRaises(type(failure)):
                    self.migrate(batch_size=2)
                self.assertEqual(list(Path(parent).iterdir()), [])
                self.assertEqual(calls, [2, 1])
                self.assertEqual(manager.population(self.client, 'source', 3), self.before)
                self.assertTrue(self.client.collection_exists('shadow'))
                self.assertEqual(self.client.count('shadow', exact=True).count, 2)
            self.client.delete_collection('shadow')

    def test_streamed_hashes_preserve_unicode_and_identifier_order(self):
        self.client.upsert('source', points=[models.PointStruct(
            id=10, vector=[1., 0.], payload={'text': '무선 "제어"\n', 'nested': {'값': ['é', 2]}})])
        before = manager.population(self.client, 'source', 4)
        result = self.migrate(maximum=4, batch_size=2, execute=False)
        self.assertEqual(result['source_sha256'], manager.digest(before))
        self.assertEqual(result['inputs_sha256'], manager.digest([point['payload']['text'] for point in before]))
        self.assertEqual([point['id'] for point in before], [1, 10, 2, 3])

    def test_source_change_while_encoding_is_rejected_before_target_creation(self):
        def encode(encoder, texts, batch_size):
            self.client.set_payload('source', payload={'changed': True}, points=[1])
            return [[1., 0., 0.] for _ in texts]

        with self.assertRaisesRegex(ValueError, 'source changed before target'):
            self.migrate(batch_size=2, embed=encode)
        self.assertFalse(self.client.collection_exists('shadow'))

    def test_streamed_explicit_inputs_reject_extra_and_duplicate_ids_before_write(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'input.jsonl'
            rows = [{'id': row['id'], 'text': 'Synthetic text.'} for row in self.before]
            for extra in ({'id': 9, 'text': 'Extra.'}, rows[0]):
                path.write_text('\n'.join(json.dumps(row) for row in [*rows, extra]))
                with self.assertRaises(ValueError):
                    self.migrate(text_field=None, inputs=path)
                self.assertFalse(self.client.collection_exists('shadow'))


class FakePrefixModel:
    """A deterministic encoder for local routing, token-budget and readback tests."""

    device = "cpu"

    def __init__(self):
        self.inputs = []
        self.tokenizer = self

    def num_special_tokens_to_add(self):
        return 2

    def __call__(self, texts, **kwargs):
        if isinstance(texts, list):
            return {"input_ids": [[ord(char) for char in text] for text in texts]}
        return {"input_ids": [ord(char) for char in texts]}

    def decode(self, tokens, **kwargs):
        return "".join(chr(token) for token in tokens)

    def encode(self, texts, **kwargs):
        if kwargs.get("normalize_embeddings") is not True:
            raise AssertionError("embedding path must request normalized vectors")
        self.inputs.extend(texts)
        return [SimpleNamespace(tolist=lambda vector=([1., 0., 0.] if "radio" in text else
                                                       [0., 1., 0.] if "channel" in text else
                                                       [0., 0., 1.]): vector) for text in texts]


if __name__ == "__main__":
    unittest.main()
