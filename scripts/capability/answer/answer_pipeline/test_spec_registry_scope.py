#!/usr/bin/env python3
"""Keep specification role identities independent of loaded corpus membership.

Spec: docs/tsg/build/standards/spec_chapter_map.yaml.
Ontology: authored role identities and actual corpus membership remain distinct.
Cycle: selected official input → scope projection → original answer audit.
배경: 미적재 규격의 역할 조회가 답변 감사 이전에 중단되는 실행 오류를 검사한다.
사용: python3 -B -m unittest discover -s scripts/capability/answer/answer_pipeline -p test_spec_registry_scope.py.
LLM 호출: 0건. 원 source registry와 합성 membership만 사용한다.
"""
from __future__ import annotations

import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spec_registry as registry
import audit_answer


class SpecificationRoleScopeTests(unittest.TestCase):
    def setUp(self):
        self.document = yaml.safe_load(registry.SPEC_CHAPTER_MAP_PATH.read_text(encoding='utf-8'))
        self.roles = {
            role: [number for number, value in self.document['spec_chapter_map'].items()
                   if value.get('role') == role
                   and registry._wg_number_from_label(value.get('wg')) is not None]
            for role in ('capability', 'rrc')
        }
        for values in self.roles.values():
            self.assertEqual(len(values), 1)
        self.original = copy.deepcopy(self.document)
        mock = patch.object(registry, 'load_registry', return_value=self.document)
        mock.start()
        self.addCleanup(mock.stop)

    def set_loaded(self, selected):
        for number, value in self.document['spec_chapter_map'].items():
            value['in_corpus'] = number in selected

    def test_partial_corpus_preserves_both_authored_role_identities(self):
        self.set_loaded({'38.211'})
        self.assertEqual(registry.capability_spec(), self.roles['capability'][0])
        self.assertEqual(registry.rrc_spec(), self.roles['rrc'][0])
        for role in self.roles:
            self.assertFalse(registry.is_in_corpus(self.roles[role][0]))
        self.assertEqual([n for n in registry.specs() if registry.is_in_corpus(n)], ['38.211'])

    def test_general_role_lookup_keeps_loaded_only_default(self):
        self.set_loaded({'38.211'})
        for role in self.roles:
            self.assertEqual(registry.specs_with_role(role), [])
            with self.assertRaises(LookupError):
                registry.spec_for_role(role)
            with self.assertRaises(LookupError):
                registry.spec_for_role(role, in_corpus_only=False)

    def test_original_full_corpus_returns_the_same_role_identities(self):
        self.assertEqual(registry.capability_spec(), registry.spec_for_role('capability'))
        self.assertEqual(registry.rrc_spec(), registry.spec_for_role('rrc'))

    def test_external_reference_membership_does_not_replace_owned_identity(self):
        selected = {number for number, value in self.document['spec_chapter_map'].items()
                    if value.get('role') in self.roles and not value.get('wg')}
        self.assertTrue(selected)
        self.set_loaded(selected)
        self.assertEqual(registry.capability_spec(), self.roles['capability'][0])
        self.assertEqual(registry.rrc_spec(), self.roles['rrc'][0])

    def test_empty_corpus_still_exposes_registered_role_identity(self):
        self.set_loaded(set())
        self.assertEqual(registry.capability_spec(), self.roles['capability'][0])
        self.assertEqual(registry.rrc_spec(), self.roles['rrc'][0])
        self.assertFalse(any(registry.is_in_corpus(n) for n in registry.specs()))

    def test_missing_authored_role_is_rejected(self):
        for number in self.roles['capability']:
            self.document['spec_chapter_map'][number]['role'] = 'core'
        with self.assertRaises(LookupError):
            registry.capability_spec()

    def test_duplicate_unloaded_authored_role_is_rejected(self):
        self.document['spec_chapter_map']['99.999'] = {
            'role': 'rrc', 'in_corpus': False, 'wg': 'RAN2'}
        with self.assertRaises(LookupError):
            registry.rrc_spec()

    def test_original_audit_classifies_plain_answer_with_partial_corpus(self):
        self.set_loaded({'38.211'})
        result = audit_answer._archetype_applicability(
            'TS 38.211 physical resource mapping',
            {'probes': [{'collection': 'ran1_ts_sections'}]},
        )
        self.assertFalse(result['capability'])
        self.assertFalse(result['cross_wg'])

    def test_original_audit_recognizes_unloaded_capability_reference(self):
        self.set_loaded({'38.211'})
        number = self.roles['capability'][0]
        result = audit_answer._archetype_applicability(f'TS {number} definition', {})
        self.assertTrue(result['capability'])
        self.assertFalse(registry.is_in_corpus(number))

    def test_original_asn1_dispatch_uses_owned_rrc_identity_when_unloaded(self):
        self.set_loaded({'38.211'})
        rrc_number = self.roles['rrc'][0]
        self.assertEqual(
            registry.collection_for_spec('38.211', kind='asn1_chunks'),
            registry.collection_for_spec(rrc_number, kind='asn1_chunks'),
        )
        self.assertFalse(registry.is_in_corpus(rrc_number))


if __name__ == '__main__':
    unittest.main()
