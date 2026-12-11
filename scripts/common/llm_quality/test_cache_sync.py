"""Cache identity and failed observations must determine the validation exit."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import validate_cache_sync as gate
from cache_utils import calculate_dataset_hash, get_cache_metadata_with_hash, verify_cache_hash


class CacheSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.phase = self.root / 'phase-1'
        self.phase.mkdir()
        self.dataset = self.phase / 'cq_test_dataset.json'
        self.cache = self.phase / 'cq_cypher_results.json'
        self.dataset.write_text(json.dumps({'questions': [{'id': 'q', 'question': 'Q', 'cypher': 'RETURN 1'}]}))
        self.addCleanup(patch.stopall)
        patch.object(gate, 'wg_dirs', return_value={'RAN1': self.root}).start()

    def write_cache(self, digest):
        self.cache.write_text(json.dumps({'metadata': {'dataset_hash': digest}, 'results': [
            {'id': 'q', 'question': 'Q', 'query': 'RETURN 1'}]}))

    def test_stale_hash_is_not_synced_even_when_rows_match(self):
        self.write_cache('stale')
        result = gate.validate_phase('RAN1', 1)
        self.assertEqual(result['status'], 'MISMATCH')
        self.assertEqual(result['matched'], 1)

    def test_missing_cache_retains_dataset_population_and_fails_main(self):
        result = gate.validate_phase('RAN1', 1)
        self.assertEqual((result['status'], result['total_cqs']), ('NO_CACHE', 1))
        with patch.object(gate, 'discover_wgs', return_value=['RAN1']), patch('sys.argv', ['check']), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gate.main(), 1)

    def test_bound_unchanged_cache_succeeds(self):
        self.write_cache(calculate_dataset_hash(self.dataset))
        self.assertEqual(gate.validate_phase('RAN1', 1)['status'], 'SYNCED')

    def test_invalid_dataset_is_a_failed_observation(self):
        self.dataset.write_text('{')
        self.assertEqual(gate.validate_phase('RAN1', 1)['status'], 'LOAD_ERROR')

    def test_duplicate_malformed_or_extra_cache_rows_do_not_pass(self):
        self.write_cache(calculate_dataset_hash(self.dataset))
        original = json.loads(self.cache.read_text())
        for rows, status in [([original['results'][0]] * 2, 'LOAD_ERROR'),
                             (['invalid'], 'LOAD_ERROR'),
                             ([{'id': 'q', 'question': 1}], 'LOAD_ERROR'),
                             (original['results'] + [{'id': 'extra'}], 'MISMATCH')]:
            with self.subTest(rows=rows):
                self.cache.write_text(json.dumps({**original, 'results': rows}))
                self.assertEqual(gate.validate_phase('RAN1', 1)['status'], status)

    def test_empty_or_duplicate_dataset_ids_are_failed_observations(self):
        for rows in ([], [{'id': 'q'}, {'id': 'q'}]):
            with self.subTest(rows=rows):
                self.dataset.write_text(json.dumps({'questions': rows}))
                self.write_cache(calculate_dataset_hash(self.dataset))
                self.assertEqual(gate.validate_phase('RAN1', 1)['status'], 'LOAD_ERROR')

    def test_null_query_is_a_failed_observation_and_can_be_retried(self):
        self.dataset.write_text(json.dumps({'questions': [{'id': 'q', 'cypher': None}]}))
        self.write_cache(calculate_dataset_hash(self.dataset))
        self.assertEqual(gate.validate_phase('RAN1', 1)['status'], 'LOAD_ERROR')
        self.dataset.write_text(json.dumps({'questions': [{'id': 'q', 'question': 'Q', 'cypher': 'RETURN 1'}]}))
        self.write_cache(calculate_dataset_hash(self.dataset))
        self.assertEqual(gate.validate_phase('RAN1', 1)['status'], 'SYNCED')

    def test_metadata_extension_cannot_replace_dataset_binding(self):
        metadata = get_cache_metadata_with_hash(self.dataset, note='fixture')
        self.assertEqual(metadata['dataset_hash'], calculate_dataset_hash(self.dataset))
        self.assertEqual(metadata['note'], 'fixture')
        for key in ('dataset_hash', 'source', 'date', 'pass'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                get_cache_metadata_with_hash(self.dataset, **{key: 'replacement'})
        self.assertEqual(verify_cache_hash(self.cache, self.dataset), (False, 'NO_CACHE'))
        self.write_cache(metadata['dataset_hash'])
        self.assertEqual(verify_cache_hash(self.cache, self.dataset), (True, 'MATCH'))


if __name__ == '__main__':
    unittest.main()
