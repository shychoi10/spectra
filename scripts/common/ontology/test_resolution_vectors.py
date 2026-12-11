"""Source generation, foreign-key and exact-text vector reuse regressions."""
from pathlib import Path
from contextlib import ExitStack, redirect_stdout
import importlib.util
import io
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/common"))
from common import axis  # noqa: E402
from common.resolution_vectors import (plan, point_id, projection, reconcile,
    select_resolution_hit, source_digest, valid_vector, scan)  # noqa: E402


class ResolutionVectorTests(unittest.TestCase):
    def test_scan_refuses_repeated_empty_cursor_and_accepts_advancing_pages(self):
        point = SimpleNamespace(id=1, payload={'text': 'synthetic'})
        for repeated in (True, False):
            with self.subTest(repeated=repeated):
                pages = [([point], 7), ([], 7)] if repeated else [
                    ([point], 7), ([], 9), ([], None)]
                client = SimpleNamespace(scroll=MagicMock(side_effect=[*pages,
                    AssertionError('repeated scroll was not refused')]))
                if repeated:
                    with self.assertRaisesRegex(ValueError, '반복'):
                        scan(client, 'synthetic')
                    self.assertEqual(client.scroll.call_count, 2)
                else:
                    self.assertEqual(scan(client, 'synthetic'), {1: point.payload})
                    self.assertEqual([c.kwargs['offset'] for c in client.scroll.call_args_list], [None, 7, 9])

    def source(self, rid="AGR-124-8.7-001", content="The final document was agreed."):
        return [dict(rid=rid, content=content, isAgreement=rid.startswith("AGR-"))]

    def project(self, rows):
        with patch("common.resolution_vectors.split_giant_section_v2", side_effect=lambda p, **_: p), \
             patch("common.resolution_vectors.count_tokens", return_value=7):
            return projection(rows)

    def test_reidentified_exact_text_reuses_vector_and_prunes_obsolete_identity(self):
        old = self.project(self.source(rid="AGR-124-8.7-002"))
        expected = self.project(self.source())
        changes = plan(expected, old)
        self.assertEqual(changes["reuse"], {next(iter(expected)): next(iter(old))})
        self.assertEqual(changes["prune"], list(old))
        self.assertEqual(changes["embed"], [])

    def test_same_identity_with_changed_meaning_requires_new_embedding(self):
        old = self.project(self.source(content="The document was withdrawn."))
        expected = self.project(self.source())
        changes = plan(expected, old)
        self.assertEqual(changes["embed"], list(expected))
        self.assertEqual(changes["reuse"], {})

    def test_metadata_change_does_not_reembed_same_text(self):
        expected = self.project(self.source())
        old = {pid: dict(payload, tokenLen=0) for pid, payload in expected.items()}
        changes = plan(expected, old)
        self.assertEqual(changes["metadata"], list(expected))
        self.assertFalse(changes["embed"])

    def test_complete_projection_is_idempotent_and_keeps_positive_coverage(self):
        expected = self.project(self.source())
        changes = plan(expected, expected)
        self.assertEqual(changes["unchanged"], list(expected))
        self.assertTrue(all(not v for k, v in changes.items() if k != "unchanged"))
        changes = plan(expected, {})
        self.assertEqual(changes["embed"], list(expected))
        self.assertFalse(changes["prune"])

    def test_approximate_text_is_never_vector_reuse_evidence(self):
        old = self.project(self.source(rid="AGR-124-8.7-002", content="The final document is agreed."))
        changes = plan(self.project(self.source()), old)
        self.assertEqual(changes["reuse"], {})
        self.assertEqual(len(changes["embed"]), 1)

    def test_source_document_events_keep_identity_scope_and_actual_agreement_type(self):
        for agreed in (True, False):
            rows = [dict(rid='DOC-112-R5-263458-b1879',
                         content='R5-263458 Actual CR title\nType: CR\nDecision: The document was agreed.',
                         isAgreement=agreed, resolutionScope='document_disposition')]
            point = next(iter(self.project(rows).values()))
            self.assertEqual(point['resolutionId'], rows[0]['rid'])
            self.assertEqual(point['isAgreement'], agreed)
            self.assertEqual(point['resolutionScope'], 'document_disposition')
            self.assertEqual(point['resolutionType'], 'DOC')
        rows[0].pop('resolutionScope')
        with self.assertRaisesRegex(ValueError, 'kind/label mismatch'):
            self.project(rows)

    def test_invalid_or_empty_source_cannot_produce_a_pruning_generation(self):
        for rows in ([], self.source(content=""), self.source() * 2,
                     [dict(rid="AGR-1", content="Text", isAgreement=False)],
                     [dict(rid="AGR-1", content="Text", isAgreement=1)],
                     [dict(rid=" ", content="Text", isAgreement=False)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.project(rows)

    def test_generation_digest_covers_content_identity_and_type(self):
        rows = self.source()
        for different in (self.source(content="Different"), self.source(rid="AGR-2"),
                          [dict(rows[0], isAgreement=False)]):
            self.assertNotEqual(source_digest(rows), source_digest(different))
        self.assertEqual(source_digest(rows), source_digest(rows))
        self.assertEqual(point_id("AGR-1#0"), point_id("AGR-1#0"))

    def test_vector_space_rejects_nan_dimension_errors_and_zero_vectors(self):
        self.assertTrue(valid_vector([1., 0.], 2))
        for value in ([float("nan"), 0.], [0., 0.], [1.], {"dense": [1., 0.]}):
            self.assertFalse(valid_vector(value, 2))

    def test_resolution_anchor_selection_preserves_score_order_and_breaks_exact_ties(self):
        helpers = SimpleNamespace(tiebreak_key=lambda h, *args: h.id)
        args = dict(bracket=set(), meetings=set(), subject=set(), res_meet={}, res_tokens={})
        hits = [SimpleNamespace(score=.8, id=2), SimpleNamespace(score=.8, id=1),
                SimpleNamespace(score=.7, id=0)]
        self.assertEqual(select_resolution_hit(hits, helpers, **args).id, 1)
        self.assertEqual(select_resolution_hit(list(reversed(hits)), helpers, **args).id, 1)

    def test_empty_and_nonfinite_resolution_candidates_fail_closed(self):
        helpers = SimpleNamespace(tiebreak_key=lambda h, *args: h.id)
        args = dict(bracket=set(), meetings=set(), subject=set(), res_meet={}, res_tokens={})
        for hits in ([], [SimpleNamespace(score=float('nan'), id=1)],
                     [SimpleNamespace(score=.8, id=0), SimpleNamespace(score=float('nan'), id=1)],
                     [SimpleNamespace(score=float('nan'), id=1), SimpleNamespace(score=.8, id=0)],
                     [SimpleNamespace(score=-.2, id=1)]):
            with self.subTest(hits=hits), self.assertRaises(ValueError):
                select_resolution_hit(hits, helpers, **args)


class GenerationFailureTests(unittest.TestCase):
    def test_anchor_refresh_closes_owned_clients_across_setup_plan_apply_and_errors(self):
        from common import resolution_vectors as module
        from neo4j import GraphDatabase

        for stage in ("space", "encoder", "driver", "plan", "apply", "query",
                      "query_interrupt", "scroll", "scroll_interrupt", "driver_close",
                      "repeat_first_scan", "repeat_second_scan"):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as td, ExitStack() as stack:
                root = Path(td)
                stack.enter_context(patch.object(axis, "PROJECT_ROOT", root))
                phase_scripts = axis.tree_path("scripts", wg="RAN1", track="email", phase=3, root=root)
                helper = phase_scripts / "neo4j/01_generate_hard_anchors.py"
                helper.parent.mkdir(parents=True)
                helper.write_text("""TOP_K = 1
SOURCE_TIER = 'fixture'
def preload(driver): return set(), {}, {'AGR-1': set()}, None
def extract_bracket_tdocs(value): return set()
def norm_meet_key(value): return value
def tokenize(value): return set()
def jaccard(left, right): return 0.0
def tiebreak_key(hit, *args): return hit.id
""", encoding="utf-8")
                phase_logs = axis.tree_path("logs", wg="RAN1", track="email", phase=3, root=root)
                phase_logs.mkdir(parents=True)
                (phase_logs / "s4_theta_derivation.json").write_text(
                    '{"theta":{"resolution":{"theta":0.5}}}', encoding="utf-8")
                source = [dict(rid="AGR-1", content="agreed", isAgreement=True)]
                generation = dict(counts={"unchanged": 1}, sourceSha256=source_digest(source))
                encoder = SimpleNamespace(model="fixture", revision="fixture", dim=2)
                other = SimpleNamespace(model="other", revision="fixture", dim=2)
                client, driver, session, tx = (MagicMock() for _ in range(4))
                point = SimpleNamespace(id=1, vector=[1., 0.], payload=dict(
                    chunkId="email#0", messageId="email", subject="fixture",
                    bracketIds=[], meetingAnchors=[]))
                hit = SimpleNamespace(id=2, score=.7, payload={"resolutionId": "AGR-1"})
                client.scroll.return_value = ([point], None)
                client.query_batch_points.return_value = [SimpleNamespace(points=[hit])]
                client.count.return_value = SimpleNamespace(count=1)
                driver.session.return_value.__enter__.return_value = session
                session.run.side_effect = lambda query: (
                    [{"mid": "email"}] if "RETURN m.id AS mid" in query
                    else SimpleNamespace(data=lambda: []))
                written = []

                def execute(query, **params):
                    if "UNWIND $rows" in query:
                        written[:] = params["rows"]
                        return SimpleNamespace(single=lambda: {"n": len(written)})
                    if "RETURN m.id AS mid" in query:
                        actual = [{**row, "properties": {key: value for key, value in row["properties"].items()
                                   if value is not None}} for row in written]
                        return SimpleNamespace(data=lambda: actual)
                    return SimpleNamespace(data=lambda: [], consume=lambda: None)

                tx.run.side_effect = execute
                session.execute_write.side_effect = lambda fn: fn(tx)
                stack.enter_context(patch.object(module, "reconcile", return_value=generation))
                stack.enter_context(patch.object(module, "read_source", return_value=source))
                stack.enter_context(patch.object(module.credentials, "neo4j_auth", return_value=("fixture", "fixture")))
                stack.enter_context(patch("qdrant_client.QdrantClient", return_value=client))
                driver_factory = stack.enter_context(patch.object(GraphDatabase, "driver", return_value=driver))
                encoder_call = stack.enter_context(patch.object(module, "encoder_for", side_effect=lambda name:
                    other if stage == "space" and name.endswith("email_chunks") else encoder))
                error = None
                if stage == "space":
                    error = ValueError
                elif stage == "encoder":
                    encoder_call.side_effect = OSError("fixture registry")
                    error = OSError
                elif stage == "driver":
                    driver_factory.side_effect = OSError("fixture graph initialization")
                    error = OSError
                elif stage in ("query", "query_interrupt"):
                    error = KeyboardInterrupt if stage.endswith("interrupt") else OSError
                    session.run.side_effect = error("fixture graph read")
                elif stage in ("scroll", "scroll_interrupt"):
                    error = KeyboardInterrupt if stage.endswith("interrupt") else OSError
                    client.scroll.side_effect = error("fixture vector read")
                elif stage in ("repeat_first_scan", "repeat_second_scan"):
                    error = ValueError
                    pages = ([([point], 7), ([], 7)] if stage == "repeat_first_scan"
                             else [([point], None), ([], 7), ([], 7)])
                    client.scroll.side_effect = [*pages,
                        AssertionError('repeated scroll was not refused')]
                elif stage == "driver_close":
                    driver.close.side_effect = OSError("fixture graph close")
                    error = OSError
                with redirect_stdout(io.StringIO()):
                    if error is not None:
                        with self.assertRaises(error):
                            module.reconcile_anchors("RAN1")
                    else:
                        result = module.reconcile_anchors("RAN1", apply=stage == "apply")
                        self.assertEqual(result["status"], "verified" if stage == "apply" else "planned")
                self.assertEqual(client.close.call_count, 1)
                self.assertEqual(driver.close.call_count, 0 if stage in ("space", "encoder", "driver") else 1)
                self.assertEqual(session.execute_write.call_count, 1 if stage == "apply" else 0)

    def test_actual_loader_publishes_verified_metrics_consumed_by_actual_cq(self):
        from common import atomic_io, credentials, embedding_registry, resolution_vectors as module
        rows = [dict(rid='AGR-1', content='split', isAgreement=True),
                dict(rid='CON-1', content='conclusion', isAgreement=False),
                dict(rid='DOC-1', content='agreed document', isAgreement=True,
                     resolutionScope='document_disposition'),
                dict(rid='DOC-2', content='other document', isAgreement=False,
                     resolutionScope='document_disposition')]
        encoder = SimpleNamespace(provider='local', dim=2, model='fixture', revision='fixture', key='fixture')
        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            root = Path(td)
            stack.enter_context(patch.object(axis, 'PROJECT_ROOT', root))
            stack.enter_context(patch.object(module, 'encoder_for', return_value=encoder))
            stack.enter_context(patch.object(module, 'read_source', return_value=rows))
            stack.enter_context(patch.object(module, 'split_giant_section_v2',
                side_effect=lambda paragraphs, **_: ['part one', 'part two'] if paragraphs == ['split'] else paragraphs))
            stack.enter_context(patch.object(module, 'count_tokens', return_value=7))
            expected = projection(rows)
            points = [SimpleNamespace(id=pid, payload=payload, vector=[1., 0.])
                      for pid, payload in expected.items()]
            client = MagicMock()
            client.collection_exists.return_value = True
            client.get_collection.return_value = SimpleNamespace(points_count=len(points),
                config=SimpleNamespace(params=SimpleNamespace(vectors=SimpleNamespace(
                    size=2))))
            # The producer accepts a Qdrant distance enum; the CQ consumes its value.
            from qdrant_client.models import Distance
            client.get_collection.return_value.config.params.vectors.distance = Distance.COSINE
            client.scroll.return_value = (points, None)
            client.retrieve.side_effect = lambda collection, ids, **_: [p for p in points if p.id in ids]
            stack.enter_context(patch('qdrant_client.QdrantClient', return_value=client))
            stack.enter_context(patch.object(module, 'embed_local', side_effect=AssertionError('no embedding')))
            stack.enter_context(patch.object(module, 'force_hf_offline', side_effect=AssertionError('no model')))
            stack.enter_context(patch('dotenv.load_dotenv'))
            stack.enter_context(patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')))
            stack.enter_context(patch.object(embedding_registry, 'encoder_for', return_value=encoder))
            loaded = []
            for relative in ('qdrant/01_load_resolution_chunks.py', 'validation/01_validate_hard_anchor_cq.py'):
                path = ROOT / 'scripts/tsg/RAN/email/RAN4/phase-3' / relative
                spec = importlib.util.spec_from_file_location('metrics_' + path.stem, path)
                target = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(target)
                loaded.append(target)
            loader, validator = loaded
            receipt = root / 'logs/tsg/RAN/email/RAN4/phase-3/resolution_embed_run.log'
            receipt.parent.mkdir(parents=True)
            old_receipt = b'previous complete receipt\xff\x00'
            receipt.write_bytes(old_receipt)

            def run(apply=True):
                output = io.StringIO()
                before = client.close.call_count
                try:
                    with redirect_stdout(output):
                        result = loader.run(estimate=False) if apply else reconcile('RAN4', apply=False)
                finally:
                    self.assertEqual(client.close.call_count, before + 1)
                return result, output.getvalue()

            self.assertEqual(run(False)[0]['status'], 'planned')
            self.assertEqual(receipt.read_bytes(), old_receipt)
            receipt.unlink()
            unrelated = root / 'unrelated-evidence.bin'
            unrelated.write_bytes(old_receipt)
            receipt.symlink_to(unrelated)
            with self.assertRaisesRegex(ValueError, 'symlink'):
                run()
            self.assertTrue(receipt.is_symlink())
            self.assertEqual(unrelated.read_bytes(), old_receipt)
            receipt.unlink()
            receipt.write_bytes(old_receipt)
            for target in ('read_source', 'scroll', 'retrieve'):
                obj = module if target == 'read_source' else client
                for error in (OSError, KeyboardInterrupt):
                    with self.subTest(target=target, error=error), patch.object(obj, target, side_effect=error('fixture')):
                        with self.assertRaises(error):
                            run()
                    self.assertEqual(receipt.read_bytes(), old_receipt)

            for error in (OSError, KeyboardInterrupt):
                with patch.object(module, 'copy_file_atomic', side_effect=error('fixture')):
                    with self.assertRaises(error):
                        run()
                self.assertEqual(receipt.read_bytes(), old_receipt)

            original_write = module.write_text_atomic
            for operation in ('fsync', 'replace'):
                for error in (OSError, KeyboardInterrupt):
                    def publish(path, text):
                        if path == receipt:
                            with patch.object(atomic_io.os, operation, side_effect=error('fixture')):
                                return original_write(path, text)
                        return original_write(path, text)
                    with self.subTest(operation=operation, error=error), patch.object(module, 'write_text_atomic', side_effect=publish):
                        with self.assertRaises(error):
                            run()
                    self.assertEqual(receipt.read_bytes(), old_receipt)
                    self.assertFalse(list(receipt.parent.glob('.*.tmp')))

            result, output = run()
            self.assertEqual(result['status'], 'verified')
            before_log = root / result['reportDirectory'] / 'before_resolution_embed_run.log'
            self.assertEqual(before_log.read_bytes(), old_receipt)
            capture = root / 'stdout.log'
            capture.write_text(output)
            metrics = validator.parse_metrics_log(receipt)
            self.assertEqual(metrics, validator.parse_metrics_log(capture))
            self.assertEqual(metrics['resolutions'], 4)
            self.assertEqual(metrics['chunks'], 5)
            self.assertEqual(metrics['multi_chunk_resolutions'], 1)
            self.assertEqual(metrics['type_counts'], {'AGR': 2, 'CON': 1, 'WA': 0, 'DOC': 1})
            driver = MagicMock()
            driver.session.return_value.__enter__.return_value.run.side_effect = lambda query: [
                {'i': row['rid']} for row in rows if 'Resolution:Agreement' not in query or row['isAgreement']]
            self.assertTrue(validator.cq_3_1(client, driver, metrics)['pass'])
            self.assertTrue(validator.cq_3_2(client, driver, metrics)['pass'])
            self.assertTrue(validator.cq_3_3(client, metrics)['pass'])
            previous = receipt.read_bytes()
            run()
            self.assertEqual(receipt.read_bytes(), previous)
            client.upsert.assert_not_called()

    class Client:
        def __init__(self):
            self.points = {9: SimpleNamespace(id=9, vector=[1., 0.], payload={"text": "old"})}
            self.deleted = []
            self.upserted = []
            self.drop_upsert = False

        def close(self):
            pass

        def collection_exists(self, name):
            return True

        def get_collection(self, name):
            return SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(
                vectors=SimpleNamespace(size=2, distance="Cosine"))))

        def scroll(self, name, **kwargs):
            return list(self.points.values()), None

        def retrieve(self, name, ids, **kwargs):
            return [self.points[pid] for pid in ids if pid in self.points]

        def upsert(self, name, points, **kwargs):
            self.upserted.extend(p.id for p in points)
            if not self.drop_upsert:
                self.points.update({p.id: p for p in points})

        def delete(self, name, selector, **kwargs):
            self.deleted.extend(selector.points)
            for pid in selector.points:
                self.points.pop(pid, None)

    def invoke(self, client, vectors, *, source_changes=False):
        rows = [dict(rid="AGR-1", content="A", isAgreement=True)]
        expected = {i: dict(resolutionId=f"AGR-{i}", chunkId=f"AGR-{i}#0", isAgreement=True,
                            resolutionType="AGR", text=f"new{i}", charLen=4, tokenLen=1,
                            resolutionScope=None) for i in (1, 2)}
        encoder = SimpleNamespace(provider="local", dim=2, model="test", revision="test", key="test")
        reads = [rows, [dict(rows[0], content="changed")]] if source_changes else None
        with tempfile.TemporaryDirectory(prefix="resolution-vectors-test-") as tmp, \
             patch.object(axis, "PROJECT_ROOT", Path(tmp)), \
             patch("qdrant_client.QdrantClient", return_value=client), \
             patch("common.resolution_vectors.encoder_for", return_value=encoder), \
             patch("common.resolution_vectors.read_source", side_effect=reads, return_value=rows), \
             patch("common.resolution_vectors.projection", return_value=expected), \
             patch("common.resolution_vectors.force_hf_offline"), \
             patch("common.resolution_vectors.rested", return_value=vectors):
            return reconcile("RAN1", apply=True, report_root=Path(tmp))

    def test_embedding_cardinality_failure_keeps_obsolete_generation(self):
        for vectors in ([], [[1., 0.]], [[1., 0.]] * 3):
            with self.subTest(count=len(vectors)):
                client = self.Client()
                with self.assertRaisesRegex(ValueError, "cardinality"):
                    self.invoke(client, vectors)
                self.assertFalse(client.deleted)
                self.assertFalse(client.upserted)
                self.assertIn(9, client.points)

    def test_source_drift_prevents_mutation(self):
        client = self.Client()
        with self.assertRaisesRegex(RuntimeError, "source changed before mutation"):
            self.invoke(client, [[1., 0.]] * 2, source_changes=True)
        self.assertFalse(client.deleted)
        self.assertFalse(client.upserted)

    def test_incomplete_positive_coverage_keeps_obsolete_points(self):
        client = self.Client()
        client.drop_upsert = True
        with self.assertRaisesRegex(RuntimeError, "Positive source projection"):
            self.invoke(client, [[1., 0.]] * 2)
        self.assertFalse(client.deleted)
        self.assertIn(9, client.points)

    def test_complete_generation_prunes_only_after_positive_coverage(self):
        client = self.Client()
        result = self.invoke(client, [[1., 0.]] * 2)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(set(client.points), {1, 2})
        self.assertEqual(client.deleted, [9])

    def test_all_five_public_loaders_use_the_same_verified_generation_path(self):
        for i in range(1, 6):
            path = axis.tree_path("scripts", wg=f"RAN{i}", track="email", phase=3, root=ROOT) / "qdrant/01_load_resolution_chunks.py"
            spec = importlib.util.spec_from_file_location(f"resolution_loader_test_{i}", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            with self.subTest(wg=i), patch.object(module, "reconcile", return_value={"status": "verified"}) as call:
                module.run(estimate=False, recreate=False)
                call.assert_called_once_with(f"RAN{i}", apply=True)


if __name__ == "__main__":
    unittest.main()
