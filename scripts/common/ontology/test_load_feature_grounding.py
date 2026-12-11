#!/usr/bin/env python3
"""test_load_feature_grounding.py — Scoped source validation and transaction guards.

Spec: operations rulebook §3/§4; selected-WG Feature loading.
Ontology: unchanged FeatureAssertion/EvidenceFragment source identity contract.
Cycle: tiny DOCX fixtures → source scope → journal → checked transaction plan.
배경: Selected WG loading must retain exact evidence checks without unrelated services.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_load_feature_grounding.py.
LLM 호출: none. Fixtures and mocked graph access only.
"""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
from xml.sax.saxutils import escape
import zipfile

import yaml
import feature_grounding as sources
import load_feature_grounding as loader
import entity_loader_common as entities
from common import atomic_io


def write_source(path, text='Actual fixture procedure definition.'):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('word/document.xml',
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>'+escape(text)+'</w:t></w:r></w:p></w:body></w:document>')
    return {'evidencePath': path.as_posix(),
            'evidenceSha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'evidenceLocator': {'paragraphs': [0], 'sections': ['']},
            'evidenceQuote': text, 'assessmentMethod': 'exact fixture source paragraph'}


def fixture(root):
    """The canonical 22 catalog identities with one local typed endpoint."""
    source_path=Path('data/corpus/tsg/RAN/formal/TS/RAN1/source/fixture.docx')
    local=write_source(root/source_path)
    local['evidencePath']=source_path.as_posix()
    foreign=deepcopy(local)
    foreign['evidencePath']='data/corpus/tsg/RAN/formal/TS/RAN2/source/foreign.docx'
    catalog={'catalog_version': 'fixture', 'features': [
        {'name': 'Fixture feature '+str(i), 'introduced_in_release': 'Rel-19',
         'spec_body_terms': ['fixture'], 'notes': 'Fixture catalog metadata'} for i in range(22)]}

    def assertion(identity,subject,obj,evidence,kind,predicate):
        return {'assertionId':identity,'subject':subject,'object':obj,
                'evidenceRows':evidence,'evidenceStatus':'source_verified',
                'assessmentMethod':'exact fixture source review','kind':kind,'predicate':predicate}

    rows=[]
    for index, feature in enumerate(catalog['features']):
        evidence=foreign if index==21 else local
        rows.append(assertion('definition-'+str(index),
            {'class':'Feature','name':feature['name']},
            {'class':'EvidenceFragment','name':loader.evidence_id(evidence)},
            [evidence],'feature_definition',loader.PROV+'wasDerivedFrom'))
    subject={'class':'Feature','name':catalog['features'][0]['name']}
    endpoint={'class':'Procedure','name':'fixture-procedure','specNumber':'38.211','sectionNumber':'6.3.1.6'}
    rows.append(assertion('local-procedure',subject,endpoint,[local],
                          'feature_procedure',loader.CORE+'hasProcedure'))
    rows.append(assertion('cross-source-procedure',subject,endpoint,[local,foreign],
                          'feature_procedure',loader.CORE+'hasProcedure'))
    rows.append(assertion('absent-endpoint',subject,dict(endpoint,name='foreign-procedure'),[foreign],
                          'feature_procedure',loader.CORE+'hasProcedure'))
    manifest={'featureAliases':{},'capabilityAliases':{},'rejectedCapabilityMentions':[],
              'assertions':rows}
    directory=root/'ontology/config';directory.mkdir(parents=True)
    path=directory/'feature_grounding_assertions.json'
    path.write_text(json.dumps(manifest))
    (directory/'feature_catalog.yaml').write_text(yaml.safe_dump(catalog))
    return manifest,catalog,path,local,foreign


class ScopedFeatureLoading(unittest.TestCase):
    def test_capability_clause_boundaries_are_shared_by_both_loaders(self):
        name = 'syntheticCapability-r99'
        manifest = {'assertions': [{'kind': 'capability_encoding', 'subject': {'name': name}}]}
        from types import SimpleNamespace
        cases = {'4.2.7.2': 'Per-Band', '4.2.7.2.1': 'Per-Band',
                 '4.2.7.20': 'Per-UE', '4.2.7.3': 'Per-Band',
                 '4.2.7.4': 'Per-BC', '4.2.7.4.1': 'Per-BC', '4.2.7.40': 'Per-UE',
                 '4.2.7.5': 'Per-BC', '4.2.7.10': 'Per-FeatureSet',
                 '4.2.7.10.1': 'Per-FeatureSet', '4.2.7.100': 'Per-UE',
                 '4.2.7.11': 'Per-FeatureSet', '4.2.7.110': 'Per-UE'}
        for section, expected in cases.items():
            with self.subTest(section=section):
                self.assertEqual(entities.capability_granularity(section), expected)
                payload = {'sectionNumber': section, 'sectionId': 'synthetic-section',
                           'specNumber': '38.306', 'text': name, 'chunkId': 'synthetic-chunk',
                           'specReleases': ['Rel-19'], 'isLatest': True}
                definitions = {name: {'section': section, 'evidence': []}}
                client = MagicMock()
                client.scroll.return_value = ([SimpleNamespace(payload=payload)], None)
                with patch.object(loader, 'current_capability_definitions', return_value=definitions), \
                     patch.object(loader, 'QdrantClient', return_value=client), \
                     patch.object(entities, 'iter_qdrant_points', return_value=iter([payload])), \
                     patch.object(sources, 'current_capability_definitions', return_value=definitions), \
                     patch.object(sources, 'canonical_capability_name', return_value=name):
                    self.assertEqual(loader.capability_seeds(manifest)[0]['granularity'], expected)
                    extracted = list(entities.extract_capability_items(None, 'synthetic', declared=[name]))
                    self.assertEqual(extracted[0].granularity_hint, expected)
                client.close.assert_called_once_with()

    def test_entity_report_failure_preserves_the_previous_complete_report(self):
        output = self.root/'reports'
        report = entities.LoaderReport('RAN2', 'CapabilityItem', True, loaded=1)
        path = entities.write_report(report, output)
        before = path.read_bytes()
        report.loaded = 2
        for name in ('fsync', 'replace'):
            with self.subTest(failure=name):
                with patch.object(atomic_io.os, name, side_effect=OSError('synthetic report failure')):
                    with self.assertRaises(OSError):
                        entities.write_report(report, output)
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(list(output.iterdir()), [path])
        entities.write_report(report, output)
        self.assertEqual(json.loads(path.read_text())['loaded'], 2)

    def test_current_catalog_size_controls_the_transaction_population_guard(self):
        tx = MagicMock()
        def query(cypher, **params):
            result = MagicMock()
            result.single.return_value = [0 if 'FeatureAssertion' in cypher else 1]
            return result
        tx.run.side_effect = query
        catalog = {'features': [{'name': 'Personal feature', 'introduced_in_release': 'Rel-19',
                                 'spec_body_terms': ['local term']}], 'catalog_version': 'personal'}
        with patch.object(loader, 'snapshot', return_value=[]):
            result = loader.apply_transaction(tx, 'RAN1', {'featureAliases': {}, 'assertions': []},
                                               {}, catalog, [], loader.digest([]))
        self.assertEqual(result['featureCount'], 1)
        tx.run.side_effect = lambda *args, **kwargs: MagicMock(single=lambda: [2])
        with patch.object(loader, 'snapshot', return_value=[]), self.assertRaisesRegex(
                ValueError, 'population differs'):
            loader.apply_transaction(tx, 'RAN1', {'featureAliases': {}, 'assertions': []},
                                     {}, catalog, [], loader.digest([]))

    def test_manifest_edit_after_parse_stops_before_database_planning(self):
        original = self.path.read_bytes()
        native_loads = json.loads
        def loads(value, *args, **kwargs):
            result = native_loads(value, *args, **kwargs)
            if value == original:
                self.path.write_bytes(original + b'\n')
            return result
        with patch.object(loader.json, 'loads', side_effect=loads), \
             patch.object(loader.GraphDatabase, 'driver') as connect:
            with self.assertRaisesRegex(ValueError, 'manifest changed'):
                loader.run(wg='RAN1', apply=True)
            connect.assert_not_called()

    def test_duplicate_feature_names_are_rejected_before_source_validation(self):
        path = self.root/'ontology/config/feature_catalog.yaml'
        catalog = yaml.safe_load(path.read_bytes())
        catalog['features'][1]['name'] = catalog['features'][0]['name']
        path.write_text(yaml.safe_dump(catalog))
        with self.assertRaisesRegex(ValueError, 'unique nonempty'):
            loader.load_manifest(validate_sources=False)

    def test_capability_service_failure_closes_client(self):
        manifest = {'assertions': [{'kind': 'capability_encoding', 'subject': {'name': 'fixture'}}]}
        client = MagicMock()
        client.scroll.side_effect = RuntimeError('synthetic scroll failure')
        with patch.object(loader, 'current_capability_definitions', return_value={}), \
             patch.object(loader, 'QdrantClient', return_value=client):
            with self.assertRaises(RuntimeError):
                loader.capability_seeds(manifest)
        client.close.assert_called_once_with()

    def setUp(self):
        self.stack=ExitStack()
        self.root=Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.manifest,self.catalog,self.path,self.local,self.foreign=fixture(self.root)
        self.stack.enter_context(patch.object(loader,'ROOT',self.root))
        self.stack.enter_context(patch.object(loader,'MANIFEST',self.path))
        self.log=self.root/'logs/common/verification/ontology_system_review'
        self.stack.enter_context(patch.object(loader,'LOG',self.log))
        self.stack.enter_context(patch.object(sources,'ROOT',self.root))
        sources.source_text.cache_clear()
        self.addCleanup(self.stack.close)
        self.addCleanup(sources.source_text.cache_clear)

    def local_ids(self):
        return {row['assertionId'] for row in self.manifest['assertions']
                if row['assertionId']!='absent-endpoint'}

    def select(self):
        return loader.select_local_assertions(self.manifest,'RAN1',self.local_ids())

    def graph(self,all_endpoints=False):
        driver=MagicMock();session=driver.__enter__.return_value.session.return_value.__enter__.return_value

        def read(function,*args):
            if function is loader.snapshot:return []
            return 'procedure-id' if args[0]['name']=='fixture-procedure' or (all_endpoints and args[0]['class']=='Procedure') else None

        session.execute_read.side_effect=read
        self.stack.enter_context(patch.object(loader.GraphDatabase,'driver',return_value=driver))
        self.stack.enter_context(patch.object(loader.credentials,'neo4j_auth',return_value=('fixture','fixture')))
        return session

    def test_available_local_sources_keep_exact_validation_and_other_wg_is_explicit(self):
        selected,fragments,excluded=self.select()
        self.assertEqual(len(selected['assertions']),22)
        self.assertEqual(len(fragments),1)
        reasons={row['assertionId']:row for row in excluded}
        self.assertEqual(reasons['definition-21']['reason'],'source_outside_selected_workgroup')
        self.assertEqual(reasons['cross-source-procedure']['missingEvidencePaths'],[self.foreign['evidencePath']])
        self.assertEqual(reasons['absent-endpoint']['reason'],'endpoint_not_local')
        self.assertNotIn('definition-21',{row['assertionId'] for row in selected['assertions']})

    def test_missing_local_source_fails_instead_of_scoped_success(self):
        (self.root/self.local['evidencePath']).unlink()
        with self.assertRaisesRegex(FileNotFoundError,'Missing local assertion source'):
            self.select()

    def test_source_without_declared_workgroup_is_required(self):
        self.manifest['assertions'][0]['evidenceRows'][0]=dict(self.local,evidencePath='source/missing.docx')
        with self.assertRaisesRegex(FileNotFoundError,'Missing local assertion source'):
            self.select()

    def test_changed_local_sha_and_quote_fail_before_any_verified_claim(self):
        self.manifest['assertions'][0]['evidenceRows'][0]=dict(self.local,evidenceSha256='wrong')
        with self.assertRaisesRegex(ValueError,'Source hash changed'):self.select()
        self.manifest['assertions'][0]['evidenceRows'][0]=dict(self.local,evidenceQuote='Invented support')
        sources.source_text.cache_clear()
        with self.assertRaisesRegex(ValueError,'Source quotation changed'):self.select()

    def test_available_cross_wg_source_sha_stays_strict(self):
        write_source(self.root/self.foreign['evidencePath'],'Changed foreign definition.')
        with self.assertRaisesRegex(ValueError,'Source hash changed'):self.select()

    def test_source_cache_cannot_hide_edits_between_scoped_runs(self):
        self.select()
        write_source(self.root/self.local['evidencePath'],'Changed local definition.')
        with self.assertRaisesRegex(ValueError,'Source hash changed'):self.select()

    def test_default_global_manifest_stays_strict_and_scoped_structure_keeps_catalog_contract(self):
        with self.assertRaises(FileNotFoundError):loader.load_manifest()
        manifest,_,_=loader.load_manifest(validate_sources=False)
        self.assertEqual(len(manifest['assertions']),25)
        manifest['assertions'][0]['evidenceStatus']='unreviewed'
        self.path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError,'Only reviewed assertions'):
            loader.load_manifest(validate_sources=False)

    def test_ran1_apply_needs_no_capability_service_and_creates_complete_journal_parent(self):
        session=self.graph()

        def apply(transaction,group,manifest,fragments,catalog,seeds,before_sha):
            self.assertEqual(group,'RAN1')
            self.assertEqual(seeds,[])
            return {'linked':[r['assertionId'] for r in manifest['assertions']],
                    'notLocal':[],'counts':{},'featureCount':22,'incompleteAssertions':0}

        session.execute_write.side_effect=lambda function,*args: apply(None,*args)
        with (patch.object(loader,'capability_seeds',side_effect=AssertionError('RAN2 service accessed')),
              patch.object(loader,'QdrantClient',side_effect=AssertionError('Qdrant accessed'))):
            receipt=loader.run(wg='RAN1',apply=True)
        self.assertEqual(receipt['sourceFragmentsValidated'],1)
        self.assertFalse(receipt['allManifestAssertionsResolved'])
        self.assertEqual(receipt['resolutionScope'],'selected_workgroup')
        record=receipt['workgroups']['RAN1']
        journal=json.loads((self.root/record['journal']).read_text())
        self.assertEqual(journal['before'],[])
        self.assertEqual(journal['beforeSha256'],loader.digest([]))
        self.assertEqual(journal['status'],'committed')
        self.assertEqual(set(record['result']['notLocal']),
                         {'definition-21','cross-source-procedure','absent-endpoint'})
        self.assertEqual(len(record['result']['linked']),22)

    def test_capability_scroll_rejects_invalid_or_repeated_offsets_and_closes_client(self):
        from types import SimpleNamespace
        name='syntheticCapability-r99'
        manifest={'assertions':[{'kind':'capability_encoding','subject':{'name':name}}]}
        payload={'sectionNumber':'4.2.7.2','text':name,'chunkId':'fixture',
                 'specReleases':['Rel-19']}
        definitions={name:{'section':'4.2.7.2','evidence':[]}}
        for offsets in ([7,None],['next',None],[7,7],['next','next'],[True],[[]],[{}]):
            with self.subTest(offsets=offsets):
                client=MagicMock()
                client.scroll.side_effect=[([SimpleNamespace(payload=payload)],offset) for offset in offsets]
                with (patch.object(loader,'QdrantClient',return_value=client),
                      patch.object(loader,'current_capability_definitions',return_value=definitions)):
                    if offsets[-1] is None:
                        self.assertEqual(loader.capability_seeds(manifest)[0]['name'],name)
                    else:
                        with self.assertRaisesRegex(ValueError,'invalid or repeated scroll offset'):
                            loader.capability_seeds(manifest)
                self.assertEqual(client.scroll.call_count,len(offsets))
                client.close.assert_called_once_with()

    def test_entity_scroll_rejects_invalid_or_repeated_offsets(self):
        from types import SimpleNamespace
        payload={'chunkId':'fixture'}
        for offsets in ([7,None],['next',None],[7,7],['next','next'],[True],[[]],[{}]):
            with self.subTest(offsets=offsets):
                client=MagicMock()
                client.count.return_value=SimpleNamespace(count=len(offsets))
                client.scroll.side_effect=[([SimpleNamespace(payload=payload,id=index)],offset)
                                           for index,offset in enumerate(offsets)]
                if offsets[-1] is None:
                    self.assertEqual(list(entities.iter_qdrant_points(client,'fixture')),
                                     [dict(payload,_pointId=index) for index in range(len(offsets))])
                else:
                    with self.assertRaisesRegex(ValueError,'invalid or repeated scroll offset'):
                        list(entities.iter_qdrant_points(client,'fixture'))
                self.assertEqual(client.scroll.call_count,len(offsets))
                self.assertEqual(payload,{'chunkId':'fixture'})
                client.close.assert_not_called()

    def test_empty_capability_set_never_opens_source_or_qdrant(self):
        with (patch.object(loader,'current_capability_definitions',side_effect=AssertionError('source accessed')),
              patch.object(loader,'QdrantClient',side_effect=AssertionError('Qdrant accessed'))):
            self.assertEqual(loader.capability_seeds(self.manifest),[])

    def test_existing_assertion_outside_validated_scope_blocks_apply_before_writes(self):
        session=self.graph()
        original=session.execute_read.side_effect

        def read(function,*args):
            if function is loader.snapshot:
                return [{'eid':'existing-assertion','labels':['FeatureAssertion'],
                         'properties':{'assertionId':'cross-source-procedure'},'relationships':[]}]
            return original(function,*args)

        session.execute_read.side_effect=read
        with self.assertRaisesRegex(ValueError,'Existing FeatureAssertions outside source-validated scope'):
            loader.run(wg='RAN1',apply=True)
        session.execute_write.assert_not_called()
        self.assertEqual(list(self.log.glob('feature_grounding_transaction_*.json')),[])

    def test_all_workgroups_still_require_global_endpoint_closure(self):
        foreign=self.root/self.foreign['evidencePath'];foreign.parent.mkdir(parents=True)
        foreign.write_bytes((self.root/self.local['evidencePath']).read_bytes())
        session=self.graph()
        with patch.object(loader,'capability_seeds',return_value=[]) as seeds:
            with self.assertRaisesRegex(ValueError,'Unresolved semantic endpoints across all workgroups'):
                loader.run()
        seeds.assert_called_once()
        session.execute_write.assert_not_called()
        self.assertFalse(self.log.exists())

    def test_all_workgroups_preserve_complete_source_and_endpoint_validation(self):
        foreign=self.root/self.foreign['evidencePath'];foreign.parent.mkdir(parents=True)
        foreign.write_bytes((self.root/self.local['evidencePath']).read_bytes())
        self.graph(all_endpoints=True)
        with patch.object(loader,'capability_seeds',return_value=[]) as seeds:
            receipt=loader.run()
        seeds.assert_called_once()
        self.assertEqual(receipt['resolutionScope'],'all_workgroups')
        self.assertEqual(receipt['sourceFragmentsValidated'],2)
        self.assertEqual(receipt['globallyResolvedAssertions'],25)
        self.assertTrue(receipt['allManifestAssertionsResolved'])
        self.assertEqual(set(receipt['workgroups']),set(loader.axis.wgs_of('RAN')))
        self.assertTrue(all(not record['scopeExcludedAssertions'] for record in receipt['workgroups'].values()))


class EntityPointSnapshotTests(unittest.TestCase):
    def test_empty_and_filtered_scans_verify_the_same_selection(self):
        selection=entities.Filter(must=[entities.FieldCondition(
            key='specNumber',match=entities.MatchValue(value='38.306'))])
        client=MagicMock()
        client.count.return_value=SimpleNamespace(count=0)
        client.scroll.return_value=([],None)
        self.assertEqual(list(entities.iter_qdrant_points(client,'selected',payload_filter=selection)),[])
        self.assertEqual(client.count.call_count,2)
        for call in client.count.call_args_list:
            self.assertEqual(call.kwargs['collection_name'],'selected')
            self.assertIs(call.kwargs['count_filter'],selection)
            self.assertIs(call.kwargs['exact'],True)
        self.assertIs(client.scroll.call_args.kwargs['scroll_filter'],selection)
        client.close.assert_not_called()

    def test_empty_middle_page_is_not_a_terminal_page(self):
        client=MagicMock()
        client.count.return_value=SimpleNamespace(count=2)
        client.scroll.side_effect=[
            ([SimpleNamespace(id=1,payload={'chunkId':'first'})],7),
            ([],9),
            ([SimpleNamespace(id=2,payload={'chunkId':'last'})],None),
        ]
        self.assertEqual([p['chunkId'] for p in entities.iter_qdrant_points(client,'fixture')],
                         ['first','last'])
        self.assertEqual([c.kwargs['offset'] for c in client.scroll.call_args_list],[None,7,9])
        self.assertEqual(client.count.call_count,2)

    def test_invalid_counts_and_point_identities_fail_closed(self):
        for count in (True,-1,1.0,None,'1'):
            with self.subTest(count=count):
                client=MagicMock()
                client.count.return_value=SimpleNamespace(count=count)
                with self.assertRaisesRegex(ValueError,'invalid exact point count'):
                    list(entities.iter_qdrant_points(client,'fixture'))
                client.scroll.assert_not_called()
        for point_id in (True,-1,None,[],{},'', ' '):
            with self.subTest(point_id=point_id):
                client=MagicMock()
                client.count.return_value=SimpleNamespace(count=1)
                client.scroll.return_value=([SimpleNamespace(id=point_id,payload={})],None)
                with self.assertRaisesRegex(ValueError,'invalid scroll point ID'):
                    list(entities.iter_qdrant_points(client,'fixture'))
        for batch in (True,0,-1,1.0):
            with self.subTest(batch=batch):
                client=MagicMock()
                with self.assertRaisesRegex(ValueError,'positive integer'):
                    list(entities.iter_qdrant_points(client,'fixture',batch=batch))
                client.count.assert_not_called()

    @staticmethod
    def facade_and_points(wg):
        names={'RAN1':'03_load_procedures.py','RAN2':'01_load_rrc_parameters.py',
               'RAN3':'01_load_rrc_parameters.py','RAN4':'04_load_performance_requirements.py',
               'RAN5':'05_load_conformance_tests.py'}
        path=entities.ROOT/'scripts/tsg/RAN/formal'/wg/'phase-3/entity-loader'/names[wg]
        spec=importlib.util.spec_from_file_location('entity_snapshot_'+wg,path)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        points=[]
        for index in (1,2):
            payload={'chunkId':f'fixture-{index}','sectionNumber':f'5.{index}',
                     'sectionId':f'fixture-section-{index}','specReleases':['Rel-19']}
            if wg=='RAN1':
                payload.update(specNumber='38.213',sectionTitle=f'Fixture procedure {index}',
                               text=f'Synthetic procedure action {index}.')
            elif wg in ('RAN2','RAN3'):
                payload.update(specNumber='38.331' if wg=='RAN2' else '38.413',
                               text=f'FixtureIE{index}-r19 ::= INTEGER',tsSectionNumber=f'5.{index}')
            elif wg=='RAN4':
                payload.update(specNumber='38.133',text=f'TEvaluate_fixture{index} = 10 ms')
            else:
                payload.update(specNumber='38.521-1',sectionTitle='Test purpose',
                               sectionNumber=f'6.{index}.1',parentSectionId=f'38.521-1-6.{index}')
            points.append(SimpleNamespace(id=index,payload=payload))
        return module,points

    def test_all_active_workgroup_facades_refuse_incomplete_scans_before_writes_and_allow_retry(self):
        import procedure_evidence
        for wg in ('RAN1','RAN2','RAN3','RAN4','RAN5'):
            module,points=self.facade_and_points(wg)
            reviews=[]
            if wg=='RAN1':
                for point in points:
                    p=point.payload
                    reviews.append({'wg':wg,'specNumber':p['specNumber'],'sectionNumber':p['sectionNumber'],
                        'procedureName':p['sectionTitle'],'unitKind':'individual_protocol_procedure',
                        'sourceQuote':p['text'],'reviewExplanation':'Synthetic reviewed action.',
                        'sourceReleases':['Rel-19'],'sourceQuoteLocator':{'chunkId':p['chunkId']},
                        'sourceChunks':[{'chunkId':p['chunkId'],'textSha256':procedure_evidence.text_sha(p),
                                         'specReleases':['Rel-19']}]})
            cases={
                'early_end':([([points[0]],None)],[2,2]),
                'duplicate_id':([([points[0],points[0]],None)],[2,2]),
                'changed_count':([(points,None)],[2,3]),
                'repeated_offset':([([points[0]],7),([],7)],[2]),
            }
            for failure,(pages,counts) in cases.items():
                with self.subTest(wg=wg,failure=failure), ExitStack() as stack:
                    broken=MagicMock()
                    broken.count.side_effect=[SimpleNamespace(count=n) for n in counts]
                    broken.scroll.side_effect=pages
                    complete=MagicMock()
                    complete.count.return_value=SimpleNamespace(count=2)
                    complete.scroll.return_value=(points,None)
                    connect=stack.enter_context(patch.object(module,'get_neo4j'))
                    stack.enter_context(patch.object(module,'get_qdrant',side_effect=[broken,complete]))
                    stack.enter_context(patch.object(procedure_evidence,'load_assessments',
                                                     return_value={'assessments':reviews}))
                    write=stack.enter_context(patch.object(module,'load_entities'))
                    report=stack.enter_context(patch.object(module,'write_report'))
                    stack.enter_context(redirect_stdout(io.StringIO()))
                    with self.assertRaises(ValueError):
                        module.main(dry_run=False)
                    connect.assert_not_called()
                    write.assert_not_called()
                    report.assert_not_called()
                    broken.close.assert_called_once_with()

                    def load_complete_snapshot(driver,cypher,rows):
                        self.assertEqual(complete.count.call_count,2)
                        self.assertEqual(len(rows),2)
                        return {'requested':len(rows),'linked':len(rows)}

                    write.side_effect=load_complete_snapshot
                    self.assertEqual(module.main(dry_run=False),0)
                    connect.assert_called_once_with(entities.RAN_CONFIGS[wg])
                    write.assert_called_once()
                    report.assert_called_once()
                    complete.close.assert_called_once_with()
                    connect.return_value.close.assert_called_once_with()


class CatalogReferenceScrollTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name('validate_feature_catalog.py')
        spec = importlib.util.spec_from_file_location('fixture_catalog_validation', path)
        self.catalog = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.catalog)

    def check(self, kind, client):
        if kind == 'ie':
            return self.catalog.cross_check_ie(client, 'FixtureIE')
        if kind == 'capability':
            return self.catalog.cross_check_capability(client, 'fixtureCapability-r99')
        with patch.object(self.catalog.spec_registry, 'is_registered', return_value=True), \
                patch.object(self.catalog.spec_registry, 'collection_for_spec', return_value='fixture_sections'):
            return self.catalog.cross_check_section(client, '38.211', '6.1')

    def test_repeated_or_invalid_offsets_stop_without_claiming_a_match(self):
        for kind in ('ie', 'section', 'capability'):
            for offsets in ([7, 7], ['next', 'later', 'next'], [True], [[]], [{}]):
                with self.subTest(kind=kind, offsets=offsets):
                    client = MagicMock()
                    client.count.return_value = SimpleNamespace(count=1)

                    def scroll(*args, **kwargs):
                        index = client.scroll.call_count - 1
                        if index >= 5:
                            raise AssertionError('synthetic scroll request limit exceeded')
                        return [], offsets[min(index, len(offsets) - 1)]

                    client.scroll.side_effect = scroll
                    if kind == 'section':
                        self.assertFalse(self.check(kind, client))
                    else:
                        with self.assertRaisesRegex(ValueError, 'invalid or repeated scroll offset'):
                            self.check(kind, client)
                    self.assertEqual(client.scroll.call_count, len(offsets))
                    client.close.assert_not_called()

    def test_advancing_empty_pages_and_normal_matches_keep_their_meaning(self):
        point = SimpleNamespace(payload={
            'asn1': {'ieName': 'FixtureIE'}, 'sectionNumber': '6.1.2',
            'text': 'fixtureCapability-r99 is supported.'})
        for kind in ('ie', 'section', 'capability'):
            for pages, expected in (([([], 7), ([point], None)], True),
                                    ([([], 'next'), ([], None)], False),
                                    ([([point], None)], True)):
                with self.subTest(kind=kind, expected=expected, pages=len(pages)):
                    client = MagicMock()
                    client.count.return_value = SimpleNamespace(count=1)
                    client.scroll.side_effect = pages
                    self.assertIs(self.check(kind, client), expected)
                    self.assertEqual(client.scroll.call_count, len(pages))
                    client.close.assert_not_called()

    def test_unknown_spec_does_not_query_a_fallback_collection(self):
        client = MagicMock()
        with patch.object(self.catalog.spec_registry, 'is_registered', return_value=False):
            self.assertFalse(self.catalog.cross_check_section(client, '99.999', '1'))
        client.count.assert_not_called()
        client.scroll.assert_not_called()


if __name__=='__main__':unittest.main()
