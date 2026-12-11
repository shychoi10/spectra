"""새 WG와 기존 소비 경로에서 접속 대상 우회가 다시 들어오는지 검사한다."""
from pathlib import Path
import tempfile
import unittest

import check_service_endpoints as policy


class EndpointPolicyTests(unittest.TestCase):
    def test_generic_environment_lookup_and_fixed_bolt_targets_are_rejected(self):
        expressions = [
            'os.getenv("NEO4J_URI", "bolt://localhost:7687")',
            'os.environ.get("NEO4J_BOLT")',
            'os.environ["NEO4J_URI"]',
            'GraphDatabase.driver("bolt://localhost:7690", auth=auth)',
            'GraphDatabase.driver("neo4j+s://approved.example:7688", auth=auth)',
            'GraphDatabase.driver("bolt://localhost", auth=auth)',
            'GraphDatabase.driver("neo4j+s://approved.example", auth=auth)',
            'GraphDatabase.driver("bolt://localhost:0", auth=auth)',
            'GraphDatabase.driver("bolt://localhost:70000", auth=auth)',
            'GraphDatabase.driver("bolt://localhost:invalid", auth=auth)',
        ]
        for wg in ('RAN1', 'RAN4', 'TSG_RAN'):
            for expression in expressions:
                with self.subTest(wg=wg, expression=expression):
                    self.assertTrue(policy.inspect_source(expression, f'scripts/tsg/RAN/formal/{wg}/phase-6/parser.py'))

    def test_registry_targets_docs_and_failure_fixture_are_accepted(self):
        relative = 'scripts/tsg/RAN/formal/RAN4/phase-6/parser.py'
        for source in ('GraphDatabase.driver(axis.bolt_uri(wg), auth=auth)',
                       'NEO4J_URI = endpoints.neo4j_uri("RAN4")',
                       '"""Example endpoint: bolt://localhost:7690"""',
                       '# os.getenv("NEO4J_URI")',
                       'unavailable = "bolt://localhost:9"'):
            with self.subTest(source=source):
                self.assertEqual(policy.inspect_source(source, relative), [])

    def test_central_qdrant_consumers_require_constant_and_grpc_is_not_http(self):
        central = next(iter(policy.CENTRAL_QDRANT_CONSUMERS))
        self.assertTrue(policy.inspect_source('QDRANT="http://localhost:6333"', central))
        self.assertEqual(policy.inspect_source('QDRANT=QDRANT_URL', central), [])
        self.assertTrue(policy.inspect_source('QdrantClient(url="http://localhost:6334")', 'scripts/audit.py'))
        self.assertTrue(policy.inspect_source('QdrantClient(url="https://localhost:6333")', 'scripts/audit.py'))
        self.assertEqual(policy.inspect_source('QdrantClient(url="http://localhost:6333")', 'scripts/audit.py'), [])

    def test_repository_scan_catches_new_files_and_does_not_import_them(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source = root / 'scripts/tsg/RAN/formal/RAN3/parser.py'
            source.parent.mkdir(parents=True)
            source.write_text('raise AssertionError("must not import")\nuri=os.getenv("NEO4J_URI")\n')
            (source.parent / 'test_fixture.py').write_text('uri="bolt://localhost:9999"')
            issues = policy.inspect_repository(root)
            self.assertEqual(len(issues), 1)
            self.assertIn('parser.py:2:', issues[0])


if __name__ == '__main__':
    unittest.main()
