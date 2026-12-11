"""Personal catalog identities and the default builder's reviewed anchor order."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

import build_feature_grounding as builder
from verify_feature_grounding import check_feature_population


class FeatureCatalogPopulationTests(unittest.TestCase):
    def test_personal_catalog_requires_exact_names_in_each_graph(self):
        catalog = {'features': [{'name': 'Personal feature'}, {'name': 'Another feature'}]}
        check_feature_population(['Another feature', 'Personal feature'], catalog)
        for names in ([], ['Personal feature'], ['Personal feature', 'Unknown feature'],
                      ['Personal feature', 'Personal feature'],
                      ['Personal feature', 'Another feature', 'Extra feature']):
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, 'identities differ'):
                check_feature_population(names, catalog)

    def test_default_builder_checks_order_and_names_before_opening_any_original(self):
        names = list(builder.REVIEWED_FEATURE_NAMES)
        for changed in (names[::-1], names[:-1], ['Personal feature', *names[1:]]):
            with self.subTest(changed=changed[:2]), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                config = root / 'ontology/config'
                config.mkdir(parents=True)
                (config / 'feature_catalog.yaml').write_text(yaml.safe_dump(
                    {'features': [{'name': name} for name in changed]}))
                with patch.object(builder, 'ROOT', root), patch.object(builder, 'source_document') as source:
                    with self.assertRaisesRegex(ValueError, 'locally reviewed assertions'):
                        builder.build()
                    source.assert_not_called()


if __name__ == '__main__':
    unittest.main()
