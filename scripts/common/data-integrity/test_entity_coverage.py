"""Backend failures remain errors and JSON mode emits one JSON document."""
import contextlib
import io
import json
import unittest
from unittest.mock import MagicMock, Mock, patch

import audit_entity_coverage as coverage


class EntityCoverageTests(unittest.TestCase):
    def test_clients_close_on_query_interrupt_and_allow_retry(self):
        driver = MagicMock()
        result = driver.session.return_value.__enter__.return_value.run.return_value
        result.single.return_value = {"c": 1, "total": 0, "linked": 0}
        result.data.return_value = []
        client = Mock()
        for failure in (RuntimeError('synthetic count failure'), KeyboardInterrupt('synthetic')):
            client.reset_mock()
            driver.reset_mock()
            client.count.side_effect = failure
            with self.subTest(error=type(failure).__name__), \
                    patch.object(coverage.credentials, 'neo4j_password', return_value='fixture'), \
                    patch.object(coverage.GraphDatabase, 'driver', return_value=driver), \
                    patch.object(coverage, 'QdrantClient', return_value=client):
                if isinstance(failure, KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        coverage.audit_ran('RAN2')
                else:
                    self.assertTrue(coverage.audit_ran('RAN2')['errors'])
                driver.close.assert_called_once_with()
                client.close.assert_called_once_with()
                client.count.side_effect = None
                client.count.return_value.count = 1
                driver.reset_mock()
                client.reset_mock()
                with patch.object(coverage.Path, 'read_text', return_value='{}'), \
                        patch.object(coverage.yaml, 'safe_load', return_value={
                            'features': ['fixture'], 'disjoint_feature_groups': []}):
                    findings = coverage.audit_ran('RAN2')
                self.assertFalse(findings['errors'])
                self.assertEqual(findings['violations'], 0)
                driver.close.assert_called_once_with()
                client.close.assert_called_once_with()

    def test_driver_failure_does_not_construct_unused_qdrant_client(self):
        with patch.object(coverage.credentials, 'neo4j_password', return_value='fixture'), \
                patch.object(coverage.GraphDatabase, 'driver', side_effect=RuntimeError('synthetic')), \
                patch.object(coverage, 'QdrantClient') as factory:
            self.assertTrue(coverage.audit_ran('RAN2')['errors'])
        factory.assert_not_called()

    def test_failed_qdrant_count_is_not_a_zero_measurement(self):
        client = Mock()
        client.count.side_effect = RuntimeError('unavailable')
        with self.assertRaisesRegex(RuntimeError, 'Qdrant count failed'):
            coverage.qdrant_count(client, 'fixture')

    def test_json_error_is_parseable_and_exits_nonzero_without_strict(self):
        findings = {'ran': 'RAN2', 'checks': [], 'violations': 0, 'errors': ['offline']}
        output = io.StringIO()
        with patch.object(coverage, 'audit_ran', return_value=findings), \
                patch('sys.argv', ['audit', '--ran', 'RAN2', '--json']), \
                contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
            coverage.main()
        self.assertEqual(stopped.exception.code, 2)
        self.assertEqual(json.loads(output.getvalue()), [findings])


if __name__ == '__main__':
    unittest.main()
