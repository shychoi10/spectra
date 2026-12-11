#!/usr/bin/env python3
"""test_vdb_vector_integrity.py — verify vector and exact-coverage guards.

Spec: scripts/common/validation/vdb_vector_integrity.py
Ontology: numerical integrity is assessed separately from source meaning.
Cycle: Qdrant protobuf fixtures → paginated audit → invalid-vector rejection.
배경: later pages and tail components must receive the same checks as the first.
사용: python3 -B -m unittest discover -s scripts/common/validation -p test_vdb_vector_integrity.py
LLM 호출: 없음. Fixtures use local memory and make no service requests.
"""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from qdrant_client import grpc as pb

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vdb_vector_integrity as audit


def row(number, vector):
    return pb.RetrievedPoint(id=pb.PointId(num=number),
                             vectors=pb.VectorsOutput(vector=pb.VectorOutput(data=vector)))


class FullVectorAuditTests(unittest.TestCase):
    def test_owned_client_closes_on_success_failure_and_interruption(self):
        for supplied in (False, True):
            for error in (None, OSError('synthetic scroll failure'), KeyboardInterrupt('synthetic cancellation')):
                with self.subTest(supplied=supplied, error=type(error).__name__):
                    space = SimpleNamespace(size=1024, distance='Cosine')
                    client = Mock()
                    client.get_collection.return_value = SimpleNamespace(config=SimpleNamespace(
                        params=SimpleNamespace(vectors=space)))
                    client.count.return_value = SimpleNamespace(count=0)
                    client.grpc_points.Scroll.return_value = pb.ScrollResponse()
                    client.grpc_points.Scroll.side_effect = error
                    with patch.object(audit, 'QdrantClient', return_value=client) as factory, \
                         patch.object(audit, 'encoder_for', return_value=SimpleNamespace(dim=1024, key='fixture')):
                        if error is None:
                            self.assertTrue(audit.audit_collection('test', client=client if supplied else None)['passed'])
                        else:
                            with self.assertRaises(type(error)) as caught:
                                audit.audit_collection('test', client=client if supplied else None)
                            self.assertIs(caught.exception, error)
                    self.assertEqual(factory.call_count, 0 if supplied else 1)
                    self.assertEqual(client.close.call_count, 0 if supplied else 1)

    def test_inventory_client_closes_before_empty_scope_or_query_failure(self):
        for error in (None, OSError('synthetic inventory failure')):
            with self.subTest(error=type(error).__name__):
                client = Mock()
                client.get_collections.return_value = SimpleNamespace(collections=[])
                client.get_collections.side_effect = error
                with patch.object(audit, 'QdrantClient', return_value=client):
                    with self.assertRaises(ValueError if error is None else OSError):
                        audit.main(['--out', '/tmp/unused-vector-audit.json'])
                client.close.assert_called_once_with()

    def run_audit(self, pages, count):
        class Client:
            def __init__(self):
                self.grpc_points = self
                self.pages = iter(pages)
                self.requests = []

            def count(self, *args, **kwargs):
                return SimpleNamespace(count=count)

            def get_collection(self, name):
                return SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(
                    vectors=SimpleNamespace(size=1024, distance='Cosine'))))

            def Scroll(self, request, timeout):
                self.requests.append(request)
                return next(self.pages)
        client = Client()
        encoder = SimpleNamespace(dim=1024, key='checked-local-space')
        with patch.object(audit, 'encoder_for', return_value=encoder):
            result = audit.audit_collection('test', client=client, limit=2)
        self.assertTrue(all(not request.with_payload.enable and request.with_vectors.enable
                            for request in client.requests))
        return result

    def test_nan_at_last_component_on_later_page_is_detected(self):
        valid = [0.0] * 1024
        valid[-1] = 1.0
        bad = list(valid)
        bad[-1] = float('nan')
        pages = [pb.ScrollResponse(result=[row(1, valid)], next_page_offset=pb.PointId(num=2)),
                 pb.ScrollResponse(result=[row(2, bad)])]
        result = self.run_audit(pages, 2)
        self.assertFalse(result['passed'])
        self.assertEqual(result['vectorIssues'], {'nonfinite': 1})
        self.assertEqual(result['uniqueIds'], 2)

    def test_nonzero_tail_validates_and_zero_or_wrong_dimension_fails(self):
        valid = [0.0] * 1024
        valid[-1] = 1.0
        result = self.run_audit([pb.ScrollResponse(result=[row(1, valid), row(2, [0.0] * 1024),
                                                           row(3, [1.0])])], 3)
        self.assertEqual(result['vectorIssues'], {'zero': 1, 'dimension': 1})
        self.assertEqual((result['normMinimum'], result['normMaximum']), (1.0, 1.0))

    def test_missing_or_duplicate_points_cannot_pass_exact_coverage(self):
        for points in ([row(1, [1.0] * 1024)],
                       [row(1, [1.0] * 1024), row(1, [1.0] * 1024)]):
            with self.subTest(points=len(points)), self.assertRaises(ValueError):
                self.run_audit([pb.ScrollResponse(result=points)], 2)

    def test_all_valid_pages_cover_exact_ids(self):
        vector = [1.0] + [0.0] * 1023
        result = self.run_audit([pb.ScrollResponse(result=[row(1, vector)], next_page_offset=pb.PointId(num=2)),
                                 pb.ScrollResponse(result=[row(2, vector)])], 2)
        self.assertTrue(result['passed'])
        self.assertEqual(result['points'], 2)
        self.assertEqual(result['vectorIssues'], {})


if __name__ == '__main__':
    unittest.main()
