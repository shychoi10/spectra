"""Archive verification rejects damaged local inventories rather than skipping rows."""
import json
import importlib.util
import io
import contextlib
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import verify_emails_etsi as verifier
from common import archive_code_year_month, load_archive_records


class ArchiveVerificationInputTests(unittest.TestCase):
    def test_malformed_or_duplicate_records_are_failed_observations(self):
        valid = json.dumps({'archive_code': '2601A'})
        for content in ('', ' \n', valid + '\n{', valid + '\n' + valid, '[]', '{"archive_code":"2613A"}'):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                (root / 'archives.jsonl').write_text(content)
                with patch.object(verifier, 'data_raw_path', return_value=root), \
                        patch.object(verifier, 'fetch_etsi_archives', return_value=({'2601A'}, 200, 'ok', 'fixture')):
                    result = verifier.verify_wg('RAN1', None)
                self.assertTrue(result['error'])
                self.assertIn('local_input_error', result['note'])

    @staticmethod
    def load(filename):
        spec = importlib.util.spec_from_file_location('fixture_' + filename, Path(__file__).with_name(filename))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_common_parser_dates_and_record_shape(self):
        self.assertEqual(archive_code_year_month('5001A_2'), (2050, 1))
        self.assertEqual(archive_code_year_month('5101A'), (1951, 1))
        for code in (None, [], '2613A', '2601A\n'):
            self.assertIsNone(archive_code_year_month(code))
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'archives.jsonl'
            path.write_text('\n' + json.dumps({'archive_code': '2601A', 'url': 'https://example.invalid'}) + '\n')
            self.assertEqual(len(load_archive_records(path, require_url=True)), 1)
            path.write_text(json.dumps({'archive_code': '2601A', 'url': None}))
            with self.assertRaises(ValueError):
                load_archive_records(path, require_url=True)

    def test_archive_producer_deduplicates_links_and_rejects_damaged_cache(self):
        module = self.load('01_crawl_archives.py')
        html = '<a href="?A1=ind2601A&amp;L=list">January</a>' * 2
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            path = root / 'archives.jsonl'
            path.write_text('prior complete inventory')
            with patch.object(module, 'data_raw_path', return_value=root), \
                    patch.object(module, 'fetch_page', return_value=None), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(module.crawl_archives('RAN1'), 0)
                self.assertEqual(path.read_text(), 'prior complete inventory')
            with patch.object(module, 'data_raw_path', return_value=root), \
                    patch.object(module, 'fetch_page', return_value=html), \
                    patch.object(module.time, 'sleep'), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(module.crawl_archives('RAN1'), 1)
            self.assertEqual(len(load_archive_records(path, require_url=True)), 1)
            path.write_text('')
            with patch.object(module, 'data_raw_path', return_value=root), \
                    patch.object(module, 'crawl_archives') as crawl, \
                    patch.object(sys, 'argv', ['01', '--wg', 'RAN1']), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(module.main(), 1)
                crawl.assert_not_called()

    def test_message_collector_refuses_bad_inventory_before_dispatch_or_changes(self):
        module = self.load('02_crawl_messages.py')
        good = {'archive_code': '2601A', 'url': 'https://example.invalid'}
        for content in ('', '{}', '[]', '{', json.dumps(good) + '\n' + json.dumps(good)):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                path = root / 'archives.jsonl'
                path.write_text(content)
                index = root / 'message_index.jsonl'
                index.write_text('prior complete index')
                with patch.object(module, 'data_raw_path', return_value=root), \
                        patch.object(module, 'log_path', return_value=root / 'logs'), \
                        patch.object(module, 'crawl_archive') as crawl, \
                        self.assertRaises(ValueError):
                    module.crawl_messages_for_wg('RAN1')
                crawl.assert_not_called()
                self.assertEqual(index.read_text(), 'prior complete index')
                self.assertEqual(path.read_text(), content)
                self.assertFalse((root / 'logs').exists())

    def test_partial_archive_is_completed_before_resume_and_stale_receipt_rechecks(self):
        module = self.load('02_crawl_messages.py')
        code = '2601A'
        records = [{'archive_code': code, 'msg_id': value} for value in ('first', 'second')]
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'archives.jsonl').write_text(json.dumps({'archive_code': code, 'url': 'https://example.invalid'}))
            index = root / 'message_index.jsonl'
            # A complete JSON row without a trailing newline is also a valid legacy index.
            index.write_text(json.dumps(records[0]))
            with patch.object(module, 'data_raw_path', return_value=root), \
                    patch.object(module, 'log_path', return_value=root / 'logs'), \
                    patch.object(module, 'crawl_archive', return_value=(code, records)) as crawl, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(module.crawl_messages_for_wg('RAN1', workers=1), 1)
                self.assertEqual(crawl.call_count, 1)
                self.assertEqual(module.crawl_messages_for_wg('RAN1', workers=1), 0)
                self.assertEqual(crawl.call_count, 1)
                self.assertEqual([json.loads(line) for line in index.read_text().splitlines()], records)
                # The receipt cannot authenticate an index that lost one saved identity.
                index.write_text(json.dumps(records[0]) + '\n')
                self.assertEqual(module.crawl_messages_for_wg('RAN1', workers=1), 1)
                self.assertEqual(crawl.call_count, 2)

    def test_interrupted_append_rolls_back_and_retry_completes_without_duplicates(self):
        module = self.load('02_crawl_messages.py')
        code = '2601A'
        records = [{'archive_code': code, 'msg_id': value} for value in ('first', 'second')]
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'archives.jsonl').write_text(json.dumps({'archive_code': code, 'url': 'https://example.invalid'}))
            index = root / 'message_index.jsonl'
            index.write_text(json.dumps(records[0]) + '\n')
            before = index.read_bytes()
            with patch.object(module, 'data_raw_path', return_value=root), \
                    patch.object(module, 'log_path', return_value=root / 'logs'), \
                    patch.object(module, 'crawl_archive', return_value=(code, records)), \
                    contextlib.redirect_stdout(io.StringIO()):
                with patch.object(module.os, 'fsync', side_effect=KeyboardInterrupt()), self.assertRaises(KeyboardInterrupt):
                    module.crawl_messages_for_wg('RAN1', workers=1)
                self.assertEqual(index.read_bytes(), before)
                self.assertFalse((root / 'logs/02_completed_archives.json').exists())
                self.assertEqual(module.crawl_messages_for_wg('RAN1', workers=1), 1)
                self.assertEqual([json.loads(line) for line in index.read_text().splitlines()], records)
                self.assertEqual(module.crawl_messages_for_wg('RAN1', workers=1), 0)

    def test_receipt_failure_retries_complete_index_and_empty_archive_is_recorded(self):
        module = self.load('02_crawl_messages.py')
        code = '2601A'
        for records in ([], [{'archive_code': code, 'msg_id': 'first'}]):
            with self.subTest(records=records), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                (root / 'archives.jsonl').write_text(json.dumps({'archive_code': code, 'url': 'https://example.invalid'}))
                with patch.object(module, 'data_raw_path', return_value=root), \
                        patch.object(module, 'log_path', return_value=root / 'logs'), \
                        patch.object(module, 'crawl_archive', return_value=(code, records)) as crawl, \
                        contextlib.redirect_stdout(io.StringIO()):
                    with patch.object(module, 'write_atomic', side_effect=OSError('receipt unavailable')), self.assertRaises(OSError):
                        module.crawl_messages_for_wg('RAN1', workers=1)
                    self.assertFalse((root / 'logs/02_completed_archives.json').exists())
                    self.assertEqual(module.crawl_messages_for_wg('RAN1', workers=1), 0)
                    self.assertEqual(crawl.call_count, 2)
                    self.assertEqual(module.crawl_messages_for_wg('RAN1', workers=1), 0)
                    self.assertEqual(crawl.call_count, 2)
                    self.assertEqual([json.loads(line) for line in (root / 'message_index.jsonl').read_text().splitlines()], records)


if __name__ == '__main__':
    unittest.main()
