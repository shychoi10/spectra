#!/usr/bin/env python3
"""test_tdoc_reconciliation_batches.py — bulk reconciliation identity guards.

Spec: source-ledger reconciliation uniqueness and unchanged full-preimage contract.
Ontology: canonical document and endpoint identity; existing properties and relations.
Cycle: batched endpoint fixtures → guarded properties → exact readback rejection.
배경: batch reads remove repeated global scans while retaining per-document checks.
사용: python3 -m unittest discover -s scripts/common/ontology -p test_tdoc_reconciliation_batches.py.
LLM 호출: none. Local mock transactions only.
"""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'.git').exists())
sys.path.insert(0,str(ROOT/'scripts/tsg/RAN/formal/common'))
import reconcile_tdoc_source_supplements as c

class Result:
 def __init__(self,rows):self.rows=rows
 def data(self):return self.rows
 def single(self):return self.rows[0]
 def consume(self):return None

class Transaction:
 def __init__(self,endpoint_rows=(),document_rows=()):self.endpoints=list(endpoint_rows);self.documents=list(document_rows);self.calls=[]
 def run(self,query,**parameters):
  self.calls.append((query,parameters))
  if 'labels(n) AS labels' in query:return Result(self.endpoints)
  if 'canonicalId' in query:return Result(self.documents)
  if query.startswith('UNWIND'):return Result([{'n':len(parameters['rows'])}])
  if 'AS element' in query:return Result([])
  raise AssertionError(query)

class BatchTests(unittest.TestCase):
 def setUp(self):
  self.row=dict(id='element1',number='R4-123456',canonicalId='tdoc:R4-123456')
  self.proposal=dict(supplementTargets=[],affected=['R4-123456'],endpoints={})
 def test_all_documents_are_checked_in_two_batch_queries(self):
  p={**self.proposal,'affected':['R4-123456','R4-123457']}
  tx=Transaction(document_rows=[self.row,dict(id='element2',number='R4-123457',canonicalId='tdoc:R4-123457')])
  c.check_endpoints(tx,p);self.assertEqual(len(tx.calls),2)
 def test_collision_or_foreign_canonical_id_is_rejected(self):
  for rows in [[self.row,self.row],[dict(self.row,canonicalId='tdoc:R4-999999')],[]]:
   with self.subTest(rows=rows),self.assertRaises(ValueError):c.check_endpoints(Transaction(document_rows=rows),self.proposal)
 def test_endpoint_label_and_uniqueness_are_preserved(self):
  p={**self.proposal,'endpoints':{'tdoc:spec/38_133':'Spec'}}
  for rows in [[dict(canonicalId='tdoc:spec/38_133',labels=['Section'])],
               [dict(canonicalId='tdoc:spec/38_133',labels=['Spec'])]*2,[]]:
   with self.subTest(rows=rows),self.assertRaises(ValueError):c.check_endpoints(Transaction(endpoint_rows=rows,document_rows=[self.row]),p)
 def test_bulk_update_keeps_full_unknown_property_readback_guard(self):
  before=dict(nodes=[dict(elementId='element1',labels=['Tdoc'],properties=dict(id='tdoc:R4-123456',tdocNumber='R4-123456',type='other',unknown='keep'))],edges=[])
  after=copy.deepcopy(before);after['nodes'][0]['labels']=['CR','Tdoc'];after['nodes'][0]['properties']['type']='CR'
  proposal={**self.proposal,'properties':{'tdoc:R4-123456':dict(type='CR')},'labels':{'tdoc:R4-123456':['CR','Tdoc']},'addEdges':[],'removeEdges':[]}
  with patch.object(c,'snapshot',side_effect=[before,after]):
   tx=Transaction(document_rows=[self.row]);c.apply_transaction(tx,proposal,before)
   self.assertTrue(any(q.startswith('UNWIND') for q,_ in tx.calls))
  after['nodes'][0]['properties']['unknown']='changed'
  with patch.object(c,'snapshot',side_effect=[before,after]),self.assertRaises(ValueError):
   c.apply_transaction(Transaction(document_rows=[self.row]),proposal,before)
if __name__=='__main__':unittest.main()
