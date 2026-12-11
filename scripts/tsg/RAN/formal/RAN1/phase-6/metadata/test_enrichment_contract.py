#!/usr/bin/env python3
"""Metadata enrichment preserves extension fields and exposes connection failure."""
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

SOURCE = Path(__file__).with_name('01_enrich_metadata.py')


def load():
    spec = importlib.util.spec_from_file_location('synthetic_enrichment', SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EnrichmentContract(unittest.TestCase):
    def test_custom_metadata_survives_and_missing_type_is_filled(self):
        module = load()
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            output = base / 'RAN1#999/R1-9999999/chunks.json'
            output.parent.mkdir(parents=True)
            metadata = dict(source=['Synthetic'], release='Rel-19', agendaItem='1',
                            title='Synthetic title', sourceSha256='keep-me')
            output.write_text(json.dumps({'metadata': metadata, 'chunks': []}))
            stats = module.update_chunks_files(base, {'R1-9999999': {
                **metadata, 'type': 'discussion'}})
            self.assertEqual(stats['updated'], 1)
            updated = json.loads(output.read_text())['metadata']
            self.assertEqual(updated['sourceSha256'], 'keep-me')
            self.assertEqual(updated['type'], 'discussion')

    def test_failed_or_interrupted_publication_preserves_chunks_and_retries(self):
        module = load()
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            output = base / 'RAN1#999/R1-9999999/chunks.json'
            output.parent.mkdir(parents=True)
            original = json.dumps({'metadata': {'sourceSha256': 'keep-me'}, 'chunks': []}).encode()
            metadata = {'R1-9999999': dict(source=['Synthetic'], release='Rel-19',
                        agendaItem='1', title='Synthetic title', type='discussion')}
            for operation in ('fsync', 'replace'):
                for error in (OSError, KeyboardInterrupt):
                    output.write_bytes(original)
                    with self.subTest(operation=operation, error=error.__name__), \
                            mock.patch(f'common.atomic_io.os.{operation}', side_effect=error('publish')):
                        if error is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                module.update_chunks_files(base, metadata)
                        else:
                            stats = module.update_chunks_files(base, metadata)
                            self.assertEqual(len(stats['errors']), 1)
                            self.assertEqual(stats['updated'], 0)
                    self.assertEqual(output.read_bytes(), original)
                    self.assertFalse(list(output.parent.glob('.*.tmp')))
                    self.assertEqual(module.update_chunks_files(base, metadata)['updated'], 1)
                    self.assertEqual(json.loads(output.read_text())['metadata']['sourceSha256'], 'keep-me')

    def test_connection_failure_has_nonzero_status_and_correct_wg(self):
        module = load()
        with mock.patch.object(sys, 'argv', ['enrich', '--wg', 'RAN5']), \
                mock.patch.object(module.axis, 'bolt_uri', return_value='bolt://synthetic:7999') as uri, \
                mock.patch.object(module.GraphDatabase, 'driver', side_effect=RuntimeError('synthetic')) as driver, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 1)
            uri.assert_called_once_with('RAN5')
            self.assertEqual(driver.call_args.args[0], 'bolt://synthetic:7999')
        self.assertEqual(module.WG_TDOC_PREFIX['RAN5'], 'R5-')

    def test_loader_default_collection_follows_selected_wg_and_accepts_override(self):
        import argparse
        from types import SimpleNamespace
        source = SOURCE.parent.parent / 'qdrant/02_load_qdrant.py'
        main = next(n for n in ast.parse(source.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'main')
        seen = []
        env = {'argparse': argparse, 'DEFAULT_WG': 'RAN1', 'Path': Path,
               'Config': SimpleNamespace, 'get_parsed_base': lambda wg: Path('synthetic') / wg,
               'load_to_qdrant': lambda config, **kwargs: seen.append(config) or 0}
        exec(compile(ast.Module(body=[main], type_ignores=[]), str(source), 'exec'), env)
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            for override in (None, 'custom_tdoc_chunks'):
                args = ['loader', '--wg', wg]
                if override:
                    args += ['--collection', override]
                with self.subTest(wg=wg, override=override), mock.patch.object(sys, 'argv', args):
                    self.assertEqual(env['main'](), 0)
                self.assertEqual(seen[-1].parsed_base, Path('synthetic') / wg)
                self.assertEqual(seen[-1].collection_name, override or f'{wg.lower()}_tdoc_chunks')

    def test_incremental_cli_rejects_ignored_flags_before_config(self):
        source = SOURCE.parent.parent / 'qdrant/02_load_qdrant.py'
        main = next(n for n in ast.parse(source.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'main')
        import argparse
        env = {'argparse': argparse, 'DEFAULT_WG': 'RAN1'}
        exec(compile(ast.Module(body=[main], type_ignores=[]), str(source), 'exec'), env)
        for flag in ('--recreate', '--resume', '--meetings', '--chunk-type'):
            args = ['loader', '--tdocs', 'R1-9999999', flag]
            if flag == '--meetings': args.append('RAN1#999')
            if flag == '--chunk-type': args.append('body')
            with self.subTest(flag=flag), mock.patch.object(sys, 'argv', args), \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                env['main']()
            self.assertEqual(exc.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
