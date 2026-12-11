"""WG source audit counterexamples use temporary files and no project outputs."""
from pathlib import Path
import contextlib
import io
import json
import tempfile
import unittest
from unittest.mock import Mock, patch

import check_wg_table_integrity as tables
import parsing_audit as parsing
import wg_defaults_audit as defaults


class WgAuditTests(unittest.TestCase):
    def test_missing_phase_does_not_produce_a_zero_violation_success(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(defaults.axis, 'tree_path', return_value=Path(directory)), \
                patch.object(defaults.sys, 'argv', ['wg_defaults_audit.py', '--wg', 'RAN2', '--phase', '999']):
            self.assertEqual(defaults.main(), 2)

    def test_annotated_lookup_tables_have_the_same_duplicate_and_value_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'table.py'
            path.write_text('mapping: dict[str, str] = {"RAN1": "ran2_tdoc_chunks", '
                            '"RAN2": "ran2_tdoc_chunks", "RAN2": "ran3_tdoc_chunks"}\n')
            with patch.object(tables, 'PROJECT_ROOT', root):
                kinds = {row['kind'] for row in tables.check_file(path)}
            self.assertEqual(kinds, {'DUPLICATE_KEY', 'VALUE_CONTAMINATION'})

    def test_trailing_comment_does_not_hide_an_executable_wrong_wg_default(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'defaults.py'
            path.write_text('collection = "ran1_tdoc_chunks"  # 참고\n'
                            '# collection = "ran1_cr_chunks"\n')
            with patch.object(defaults, 'PROJECT_ROOT', root):
                issues = defaults.check_file(path, 'RAN2')
            self.assertEqual([(row['line'], row['category']) for row in issues], [(1, 'COLLECTION')])

    def test_unreadable_and_invalid_python_sources_are_reported_as_failed_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'bad.py'
            with patch.object(defaults, 'PROJECT_ROOT', root):
                path.write_bytes(b'\xff')
                self.assertEqual(defaults.check_file(path, 'RAN2')[0]['category'], 'READ_ERROR')
                path.write_text('def broken(:\n')
                self.assertEqual(defaults.check_file(path, 'RAN2')[0]['category'], 'PARSE_ERROR')


class MeetingOrphanQueryTests(unittest.TestCase):
    def test_meeting_orphan_query_accepts_a_relationship_in_either_direction(self):
        query = parsing.AUDIT_QUERIES['property_meeting']
        # Incoming-only and outgoing-only Meetings are connected. An undirected
        # existence check covers both; two directed MATCH clauses require both.
        self.assertRegex(query, r'NOT EXISTS\s*\{\s*MATCH\s+\(m\)-\[\]-\(\)\s*\}')
        self.assertNotIn('MATCH (m)<-[]-() MATCH (m)-[]->()', query)

    def test_meeting_orphan_http_result_is_preserved_in_audit_evidence(self):
        # Four graph cases: no edge, incoming-only, outgoing-only, both directions.
        # Only the first is isolated. This fixture checks the real HTTP/evidence
        # path; Cypher syntax is checked separately, without starting Neo4j.
        query = parsing.AUDIT_QUERIES['property_meeting']
        payload = {'results': [{'columns': ['total', 'null_mn', 'stale_no_rels'],
                               'data': [{'row': [4, 0, 1]}]}], 'errors': []}
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = json.dumps(payload).encode()
        with patch.object(parsing, 'AUDIT_QUERIES', {'property_meeting': query}), \
                patch.object(parsing.credentials, 'neo4j_http_authorization',
                             return_value='Basic fixture-authorization'), \
                patch.object(parsing.urlrequest, 'urlopen', return_value=response) as opening, \
                contextlib.redirect_stdout(io.StringIO()):
            result = parsing.audit_wg('RAN1')
        request = opening.call_args.args[0]
        self.assertEqual(json.loads(request.data)['statements'], [{'statement': query}])
        opening.assert_called_once()
        self.assertEqual(result['evidence']['property_meeting']['rows'], [[4, 0, 1]])
        self.assertEqual(result['evidence']['property_meeting']['columns'],
                         ['total', 'null_mn', 'stale_no_rels'])
        self.assertNotIn('error', result['evidence']['property_meeting'])


if __name__ == '__main__':
    unittest.main()
