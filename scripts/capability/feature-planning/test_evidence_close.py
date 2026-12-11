"""Structured rendering remains required when an evidence workflow is attached."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import synthesize


class EvidenceCloseTests(unittest.TestCase):
    def setUp(self):
        self.log_root = synthesize.PROJECT_ROOT / 'logs'
        self.created_log_root = not self.log_root.exists()
        self.log_root.mkdir(exist_ok=True)

    def tearDown(self):
        if self.created_log_root:
            try:
                self.log_root.rmdir()
            except OSError:
                pass  # Another test may now own files under this shared root.

    def rendered(self, root):
        case = root / 'case'
        case.mkdir()
        (case / synthesize.SYNTHESIS_NAME).write_text('{"schema":"synthetic"}')
        source = root / 'source.json'
        source.write_text('{"unit":"synthetic"}')
        log = {'truncation': {'sources': [{
            'path': source.relative_to(synthesize.PROJECT_ROOT).as_posix(),
            'sha256': synthesize.sha256_file(source)}]}}
        with patch.object(synthesize.plan_split, 'write_split'):
            synthesize.write_case(case, log, '# Scope\n', '# Plan\n', '# Evidence\n')
        return case, log, source

    def test_synthesis_source_and_output_mutations_require_rerender(self):
        with tempfile.TemporaryDirectory(dir=synthesize.PROJECT_ROOT / 'logs', prefix='evidence-close-test-') as tmp:
            case, log, source = self.rendered(Path(tmp))
            synthesize.verify_render_binding(case, log)
            for target in [case / synthesize.SYNTHESIS_NAME, source, case / synthesize.PLAN_NAME]:
                with self.subTest(target=target.name):
                    original = target.read_bytes()
                    target.write_bytes(original + b' changed')
                    with self.assertRaises(ValueError):
                        synthesize.verify_render_binding(case, log)
                    target.write_bytes(original)
            synthesize.verify_render_binding(case, log)

    def test_close_checks_render_before_workflow_and_writes_no_partial_binding(self):
        with tempfile.TemporaryDirectory(dir=synthesize.PROJECT_ROOT / 'logs', prefix='evidence-close-test-') as tmp:
            root = Path(tmp)
            case, log, source = self.rendered(root)
            (case / synthesize.SYNTHESIS_NAME).write_text('{}')
            before = (case / synthesize.LOG_NAME).read_bytes()
            with self.assertRaises(ValueError):
                synthesize.close_case(case, [root / 'unrun-workflow'])
            self.assertEqual(before, (case / synthesize.LOG_NAME).read_bytes())

    def test_direct_render_helper_drift_requires_rerender(self):
        for module in (synthesize.plan_doc, synthesize.layer_sweep, synthesize.release_registry,
                       synthesize.spec_registry, synthesize.plan_split):
            with self.subTest(helper=module.__name__), tempfile.TemporaryDirectory(
                    dir=synthesize.PROJECT_ROOT / 'logs', prefix='evidence-close-test-') as tmp:
                root = Path(tmp)
                helper = root / 'render_helper.py'
                helper.write_text('# original helper\n')
                with patch.object(module, '__file__', str(helper)):
                    case, log, _ = self.rendered(root)
                    self.assertIn(helper.relative_to(synthesize.PROJECT_ROOT).as_posix(),
                                  [row['path'] for row in log['render_binding']['inputs']])
                    synthesize.verify_render_binding(case, log)
                    helper.write_text('# changed helper\n')
                    with self.assertRaisesRegex(ValueError, 'render inputs or outputs changed'):
                        synthesize.verify_render_binding(case, log)

    def test_actual_close_parser_forwards_workflow_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            workflow = str(Path(tmp) / 'workflow')
            argv = ['synthesize', '--case-id', 'synthetic', '--case-dir', tmp,
                    '--close', '--evidence-workflow', workflow]
            with patch.object(sys, 'argv', argv), patch.object(synthesize, 'close_case',
                    return_value={'closed': True, 'answer_sha256': 'synthetic', 'regenerated': False}) as close, redirect_stdout(io.StringIO()):
                self.assertEqual(synthesize.main(), 0)
            close.assert_called_once_with(Path(tmp), [Path(workflow)])

    def test_workflow_close_requires_structured_synthesis(self):
        with tempfile.TemporaryDirectory(dir=synthesize.PROJECT_ROOT / 'logs', prefix='evidence-close-test-') as tmp:
            case, log, _ = self.rendered(Path(tmp))
            (case / synthesize.SYNTHESIS_NAME).unlink()
            log['render_binding'] = synthesize.render_binding(case, log)
            with self.assertRaisesRegex(ValueError, 'synthesis.json'):
                synthesize.verify_render_binding(case, log)


if __name__ == '__main__':
    unittest.main()
