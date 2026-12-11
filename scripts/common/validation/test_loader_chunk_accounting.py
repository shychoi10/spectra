"""Synthetic loader scopes exercise the static accounting gate without a DB."""
import unittest

from check_loader_chunk_accounting import audit_source


BALANCED = '''
def load(items, q):
    loaded = failed = 0
    for item in items:
        if item is None:
            failed += 1
            continue
        q.upsert(item)
        loaded += 1
    if loaded + failed != len(items):
        raise ValueError('accounting')
'''


class LoaderScopeTests(unittest.TestCase):
    def test_balance_is_attached_to_its_loader(self):
        self.assertEqual(audit_source(BALANCED), ([], True, True))
        unrelated = BALANCED.replace('q.upsert(item)', 'consume(item)')
        unbalanced = BALANCED.replace('    if loaded + failed != len(items):\n'
                                      "        raise ValueError('accounting')\n", '')
        self.assertEqual(audit_source(unrelated.replace('def load(', 'def helper(') + unbalanced),
                         ([], False, True))
        self.assertEqual(audit_source(BALANCED.replace('def load(', 'def first(') + unbalanced),
                         ([], False, True))

    def test_unreachable_logging_does_not_account_for_a_drop(self):
        source = BALANCED.replace('failed += 1\n            continue',
                                  "continue\n            print('lost')")
        drops, balanced, any_drop = audit_source(source)
        self.assertEqual(len(drops), 1)
        self.assertFalse(balanced)
        self.assertTrue(any_drop)

    def test_nested_helper_does_not_supply_outer_scope_evidence(self):
        nested = '\n'.join('    ' + line for line in BALANCED.splitlines())
        source = 'def wrapper(items, q):\n' + nested + '''
    for item in items:
        if item is None:
            continue
        q.upsert(item)
'''
        drops, balanced, any_drop = audit_source(source)
        self.assertEqual(len(drops), 1)
        self.assertFalse(balanced)
        self.assertTrue(any_drop)


if __name__ == '__main__':
    unittest.main()
