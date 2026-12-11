#!/usr/bin/env python3
"""Regular and additional meetings with one numeric number retain distinct CR checks."""
import ast
from dataclasses import dataclass
from pathlib import Path
import unittest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())


class MeetingScope(unittest.TestCase):
    def test_additional_meeting_does_not_borrow_regular_meeting_evidence(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg):
                path = ROOT / f'scripts/tsg/RAN/formal/RAN{wg}/phase-11/validation/post_validate.py'
                names = {'CQResult', 'Phase11PostValidator'}
                nodes = [n for n in ast.parse(path.read_text()).body
                         if isinstance(n, ast.ClassDef) and n.name in names]
                env = dict(dataclass=dataclass, Path=Path, Phase11Config=object, ValidationReport=object)
                exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), env)
                validator = object.__new__(env['Phase11PostValidator'])
                meetings = [dict(identity=f'RAN{wg}#132', number=132, reason=1, clauses=1, linked=1),
                            dict(identity=f'RAN{wg}#132bis', number=132, reason=0, clauses=1, linked=0)]
                def query(text, **params):
                    if 'meeting' in params:
                        selected = [m for m in meetings if m['identity'] == params['meeting']]
                    else:
                        selected = [m for m in meetings if m['number'] == params['num']]
                    if 'AS pack' in text:
                        return [dict(pack=len(selected), cnt=sum(m['reason'] for m in selected))]
                    if 'AS total_with_clauses' in text:
                        return [dict(total_with_clauses=sum(m['clauses'] for m in selected),
                                     with_relation=sum(m['linked'] for m in selected))]
                    return [dict(cnt=len(selected))]
                validator._cypher = query
                target = f'RAN{wg}#132bis'
                self.assertFalse(validator.cq_cr_k1(target).passed)
                self.assertFalse(validator.cq_cr_k2(target).passed)
                self.assertEqual(validator.cq_cr_k3(target).value, 1)
                self.assertTrue(validator.cq_cr_k1(f'RAN{wg}#132').passed)
                self.assertTrue(validator.cq_cr_k2(f'RAN{wg}#132').passed)


if __name__ == '__main__':
    unittest.main()
