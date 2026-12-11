"""Use synthetic records to check direct-channel numeric boundaries."""
import importlib.abc
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import patch

import numpy as np

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/email/common/phase-5'))
import prepare_direct_channel_probes as probes


class EmptyLoader(importlib.abc.Loader):
    def create_module(self, spec):
        return None

    def exec_module(self, module):
        pass


class DirectChannelNumericTests(unittest.TestCase):
    def load(self, filename):
        path = ROOT / 'scripts/tsg/RAN/email/RAN1/phase-5' / filename
        spec = importlib.util.spec_from_file_location('direct_numeric_fixture', path)
        module = importlib.util.module_from_spec(spec)
        original_spec = importlib.util.spec_from_file_location
        original_read = Path.read_text
        manifest = dict(theta_E=dict(value=.5, null_distribution=dict(n_sample_chunks=1)),
                        limit_cap=dict(value=1), verification_answer_agnostic=dict(examples=[]))

        def file_spec(name, source, *args, **kwargs):
            if name == 'deliberation_context':
                return importlib.util.spec_from_loader(name, EmptyLoader())
            return original_spec(name, source, *args, **kwargs)

        def read(path, *args, **kwargs):
            if path.name == 's6_direct_channel_manifest.json':
                return json.dumps(manifest)
            if path.name == 's3_injection_manifest.json':
                return json.dumps(dict(hard=dict(global_topk_p99=1)))
            return original_read(path, *args, **kwargs)

        with (patch.dict(sys.modules, {'board_semantic_probe': ModuleType('board_semantic_probe')}),
              patch.dict(os.environ), patch.object(probes, 'read_probes', return_value=dict(examples=[])),
              patch.object(importlib.util, 'spec_from_file_location', side_effect=file_spec),
              patch.object(Path, 'read_text', read)):
            spec.loader.exec_module(module)
        return module

    def test_independent_cosine_paths_reject_corrupt_vectors(self):
        for filename, name in [('qdrant/01_direct_channel_theta.py', 'cosine'),
                               ('validation/02_validate_direct_channel_cq.py', '_cosine')]:
            module = self.load(filename)
            cosine = getattr(module, name)
            self.assertEqual(cosine(np.array([1., 0.]), np.array([0., 1.])), 0.)
            self.assertEqual(cosine(np.array([1., 0.]), np.array([1., 0.])), 1.)
            for left in ([], [1.], [[1.], [0.]], [float('nan'), 0.],
                         [float('inf'), 0.], [0., 0.], [1e308, 0.]):
                with self.subTest(filename=filename, vector=left), np.errstate(over='ignore'):
                    with self.assertRaises(ValueError):
                        cosine(np.array(left), np.array([1., 0.]))

    def test_bad_cap_stops_before_embedding_or_service_access(self):
        module = self.load('qdrant/01_direct_channel_theta.py')
        for cap in (True, 0, -1, 1.5, module.DEEP_SEARCH + 1):
            with (patch.object(module, 'read_probes', return_value=dict(examples=[])),
                  patch.object(Path, 'read_text', return_value=json.dumps(dict(hard=dict(global_topk_p99=cap)))),
                  patch.object(module, 'qpost') as request):
                with self.assertRaisesRegex(ValueError, 'global_topk_p99'):
                    module.main()
                request.assert_not_called()


if __name__ == '__main__':
    unittest.main()
