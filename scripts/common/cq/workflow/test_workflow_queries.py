"""Workflow suggestions preserve executable clauses and acronym boundaries."""
import re
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import validate_workflow_cq as workflow
from validate_workflow_cq import CQValidator
from workflow_cypher_queries import WORKFLOW_CYPHER_QUERIES


class WorkflowQueryTests(unittest.TestCase):
    def test_duplicate_or_malformed_workflows_fail_before_connection(self):
        row = {"workflow_id": "fixture", "questions": [{"step": 1, "question": "Fixture?"}]}
        payloads = ({"workflows": [row, row]}, {"workflows": []},
                    {"workflows": [{**row, "questions": row["questions"] * 2}]},
                    {"workflows": [{**row, "questions": [{"step": True, "question": "Fixture?"}]}]})
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "questions.json"
            for payload in payloads:
                path.write_text(json.dumps(payload))
                with self.subTest(payload=payload), self.assertRaises(ValueError):
                    workflow.load_questions(path)

    def test_connection_failure_closes_driver_without_writing_report(self):
        driver = MagicMock()
        driver.verify_connectivity.side_effect = RuntimeError("fixture connectivity failure")
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "questions.json"
            path.write_text(json.dumps({"workflows": [{"workflow_id": "fixture",
                "questions": [{"step": 1, "question": "Fixture?"}]}]}))
            with patch("sys.argv", ["validator", str(path)]), \
                    patch.object(workflow, "WORKFLOW_CYPHER_QUERIES", {"fixture": {1: "RETURN 1"}}), \
                    patch.object(workflow.credentials, "neo4j_auth", return_value=("fixture", "fixture")), \
                    patch.object(workflow.GraphDatabase, "driver", return_value=driver), \
                    patch.object(workflow, "REPORT_OUTPUT", Path(name) / "report.md"), \
                    redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError):
                workflow.main()
            driver.close.assert_called_once()
            self.assertFalse((Path(name) / "report.md").exists())

    def test_suggestion_does_not_comment_out_return(self):
        query = "MATCH (a) WHERE a.content CONTAINS 'beam' RETURN a"
        fixed = CQValidator.__new__(CQValidator).generate_fixed_cypher(query,
                {'beam': {'expanded_pattern':'beam', 'expanded_terms':['beam']}})
        executable = '\n'.join(line for line in fixed.splitlines() if not line.lstrip().startswith('//'))
        self.assertEqual(executable, query)

    def test_regex_suggestion_preserves_backslashes_quotes_and_controls(self):
        query = "MATCH (a) WHERE a.content =~ '(?i).*beam.*' RETURN a"
        validator = CQValidator.__new__(CQValidator)
        for pattern in (r'beam|a\\b', r'\bbeam\b', "beam|O'Reilly", 'beam|line\nnext'):
            with self.subTest(pattern=pattern):
                fixed = validator.generate_fixed_cypher(query, {
                    'beam': {'expanded_pattern': pattern, 'expanded_terms': ['beam']}})
                literal = fixed.split('=~ ', 1)[1].removesuffix(' RETURN a')
                self.assertEqual(json.loads(literal), f'(?i).*{pattern}.*')
                self.assertTrue(fixed.endswith(' RETURN a'))

    def test_search_term_order_and_empty_exception_are_stable(self):
        validator = CQValidator.__new__(CQValidator)
        validator.driver = MagicMock()
        validator.driver.session.side_effect = RuntimeError()
        self.assertEqual(validator.extract_search_terms(
            "WHERE a CONTAINS 'second' OR b CONTAINS 'first' OR c CONTAINS 'second'"),
            ['second', 'first'])
        result = validator.validate_single_cq('fixture', 1, 'RETURN 1')
        self.assertEqual((result['status'], result['error']), ('ERROR', 'RuntimeError'))

    def test_short_acronyms_do_not_match_ordinary_words(self):
        for workflow, step, negative, positive in [('WF-NA-04',1,'HARQ','AR'),
                    ('WF-NA-05',1,'chair','AI'), ('WF-NA-10',2,'release','SE')]:
            query = WORKFLOW_CYPHER_QUERIES[workflow][step]
            pattern = re.search(r"=~ '([^']+)'", query).group(1)
            self.assertIsNone(re.fullmatch(pattern, negative), (workflow, negative))
            self.assertIsNotNone(re.fullmatch(pattern, positive), (workflow, positive))

    def test_meeting_crs_require_a_decision_reference(self):
        query = WORKFLOW_CYPHER_QUERIES['WF-NA-06'][4]
        self.assertIn('UNWIND agreements AS agr', query)
        self.assertIn('(agr)-[:REFERENCES]->(cr:CR)', query)
        self.assertNotIn('OPTIONAL MATCH (cr:CR)', query)

    def test_section_outputs_preserve_release_identity(self):
        for workflow, steps in WORKFLOW_CYPHER_QUERIES.items():
            for step, query in steps.items():
                if ':Section' in query:
                    with self.subTest(workflow=workflow, step=step):
                        self.assertIn('sec.sectionId AS section', query)


if __name__ == '__main__':
    unittest.main()
