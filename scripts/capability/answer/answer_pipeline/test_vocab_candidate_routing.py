"""Vocabulary scope and candidate propagation, independent of answer selection."""
import json
import io
import shlex
import sys
from contextlib import ExitStack, redirect_stdout
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import retrieve
import generate_answer

class VocabCandidateRouting(unittest.TestCase):
    def test_printed_validation_command_preserves_original_question_and_workgroup(self):
        for ran_number, question_text in (
                (1, ''),
                (2, 'Synthetic question with "quotes" and $HOME; literal text'),
                (2, '--literal-question-text'),
                (3, "Synthetic question's original scope")):
            with self.subTest(ran_number=ran_number), tempfile.TemporaryDirectory(
                    prefix='spectra-validation-command-') as directory:
                root = Path(directory)
                answer = root / 'answer.md'
                answer.write_text('Synthetic answer.\n')
                context = {'v3_catalog_enum': {
                    'ie_enums': [], 'section_enums': [], 'capability_enums': []}}
                validation = {'summary': {
                    'real_hallucinations': 0, 'section_ungrounded_v2': 0,
                    'glossary_invented_labels_total': 0}, 'grounding': {}}
                argv = ['generate_answer.py', '--q', 'AUX_SYNTHETIC_SCOPE',
                        '--ran-number', str(ran_number)]
                if question_text:
                    argv += [f'--question-text={question_text}']
                with patch.object(generate_answer, 'PROJECT_ROOT', root), \
                        patch.object(generate_answer, 'build_v3_retrieval_log',
                                     return_value=context) as build, \
                        patch.object(generate_answer, 'post_validate',
                                     return_value=validation) as validate, \
                        patch('qdrant_client.QdrantClient') as client:
                    printed = io.StringIO()
                    with patch.object(sys, 'argv', argv), redirect_stdout(printed):
                        generate_answer.main()
                    build.assert_called_once_with(
                        'AUX_SYNTHETIC_SCOPE', root / (
                            'logs/capability/answer/improvements/'
                            'aux_synthetic_scope_retrieval_log_v3_dryrun.json'),
                        question_text=question_text, ran_number=ran_number)
                    validate.assert_not_called()
                    prefix = '합성 후 grounding 검증: '
                    command = next(line.strip().split(prefix, 1)[1]
                                   for line in printed.getvalue().splitlines()
                                   if line.strip().startswith(prefix))
                    replay = shlex.split(command)
                    self.assertEqual(replay[:2], ['python3', 'generate_answer.py'])
                    self.assertEqual(replay.count('--validate'), 1)
                    self.assertEqual(replay[replay.index('--validate') + 1], 'answer.md')
                    # Only the answer's artifact path changes for this temporary fixture.
                    replay[replay.index('--validate') + 1] = str(answer)
                    build.reset_mock()
                    with patch.object(sys, 'argv', replay[1:]), \
                            redirect_stdout(io.StringIO()):
                        generate_answer.main()
                    self.assertEqual(build.call_args.kwargs['ran_number'], ran_number)
                    self.assertEqual(build.call_args.kwargs['question_text'], question_text)
                    self.assertEqual(build.call_args.args[0], 'AUX_SYNTHETIC_SCOPE')
                    validate.assert_called_once_with('Synthetic answer.\n', context)
                    client.assert_not_called()
                self.assertEqual(list(root.iterdir()), [answer])

    def test_client_closes_after_success_and_each_retrieval_failure(self):
        snapshot = {'matched_features': [], 'activated_synonym_groups': []}
        for failure in (None, 'vocabulary', 'cached_json', 'catalog', 'publication', 'injection'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory(
                    prefix='spectra-client-lifecycle-') as directory, ExitStack() as stack:
                root = Path(directory)
                output = root / 'context.json'
                output.write_bytes(b'{"previous":true}\n')
                stack.enter_context(patch.object(generate_answer, 'PROJECT_ROOT', root))
                client = stack.enter_context(patch('qdrant_client.QdrantClient'))
                vocabulary = stack.enter_context(patch.object(
                    retrieve, 'build_vocab_snapshot', return_value=snapshot))
                catalog = stack.enter_context(patch.object(
                    retrieve, 'search_with_catalog_enum', return_value={}))
                injection = stack.enter_context(patch(
                    'deliberation_context.build_deliberation_context', return_value={}))
                if failure == 'vocabulary':
                    vocabulary.side_effect = RuntimeError('synthetic vocabulary failure')
                elif failure == 'cached_json':
                    cache = root / 'logs/capability/answer/improvements/fixture_retrieval_log.json'
                    cache.parent.mkdir(parents=True)
                    cache.write_text('{')
                elif failure == 'catalog':
                    catalog.side_effect = RuntimeError('synthetic catalog failure')
                elif failure == 'publication':
                    stack.enter_context(patch.object(generate_answer, 'write_json_atomic',
                                                     side_effect=OSError('synthetic publication failure')))
                elif failure == 'injection':
                    injection.side_effect = RuntimeError('synthetic injection failure')
                if failure in ('vocabulary', 'cached_json', 'catalog', 'publication'):
                    with self.assertRaises((RuntimeError, json.JSONDecodeError, OSError)):
                        generate_answer.build_v3_retrieval_log('fixture', output)
                    self.assertEqual(output.read_bytes(), b'{"previous":true}\n')
                else:
                    result = generate_answer.build_v3_retrieval_log('fixture', output)
                    self.assertEqual(result['v2_base'], {})
                    if failure == 'injection':
                        self.assertEqual(result['_deliberation_context']['status'], 'unavailable')
                client.return_value.close.assert_called_once_with()

    def test_declared_ie_candidates_keep_source_and_filter_foreign_spec(self):
        snapshot={'matched_features':[], 'activated_synonym_groups':[{'group':'synthetic','matched_terms':['mobility'], 'related_ies_38_331':['38.331-ExampleConfig-r18','OtherConfig-r17','38.423-ForeignIE']} ]}
        seeds=retrieve.vocab_to_retrieval_seeds(snapshot)
        self.assertEqual(seeds['ie_prefixes'],['ExampleConfig','OtherConfig'])
        self.assertEqual(seeds['source_features'],[])
        self.assertEqual(seeds['source_synonym_groups'][0]['matched_terms'],['mobility'])
        self.assertIn('no asserted feature relation',seeds['semantics'])

    def test_explicit_wg_controls_vocab_and_candidate_catalog(self):
        snapshot={'matched_features':[],'activated_synonym_groups':[{'group':'synthetic','related_ies_38_331':['ExampleConfig-r18']}], 'ran_number':3}
        with tempfile.TemporaryDirectory() as directory, patch('qdrant_client.QdrantClient'), \
             patch.object(retrieve,'build_vocab_snapshot',return_value=snapshot) as vocabulary, \
             patch.object(retrieve,'search_with_catalog_enum',return_value={}) as catalog, \
             patch('deliberation_context.build_deliberation_context',return_value={}):
            output=Path(directory)/'context.json'
            result=generate_answer.build_v3_retrieval_log('AUX_UNREGISTERED_SCOPE',output,question_text='unchanged source question',ran_number=3)
            vocabulary.assert_called_once_with('unchanged source question',ran_number=3)
            self.assertEqual(catalog.call_args.kwargs['ran_number'],3)
            self.assertEqual(catalog.call_args.kwargs['question'],'unchanged source question')
            self.assertEqual(catalog.call_args.kwargs['ie_prefixes'],['ExampleConfig'])
            self.assertEqual(result['_feature_auto_seeds'],{})
            self.assertEqual(result['metadata']['ran_number'],3)
            self.assertTrue(output.exists())

    def test_mixed_generated_section_locators_keep_only_actual_ie_candidates(self):
        snapshot={'activated_synonym_groups':[{'group':'generated','related_sections':[
            '38.331-5.3.5','38.331-A','38.331-ExampleConfig','38.331-MIB','38.423-MessageType']} ]}
        seeds=retrieve.vocab_to_retrieval_seeds(snapshot)
        self.assertEqual(seeds['ie_prefixes'],['ExampleConfig','MIB'])
        self.assertEqual(seeds['source_synonym_groups'][0]['ieCandidates'][0]['sourceField'],'related_sections')

    def test_default_wg_remains_one_and_expansion_context_is_not_a_query(self):
        snapshot={'matched_features':[], 'activated_synonym_groups':[], 'expanded_queries':['not executed']}
        with tempfile.TemporaryDirectory() as directory, patch('qdrant_client.QdrantClient'), \
             patch.object(retrieve,'build_vocab_snapshot',return_value=snapshot) as vocabulary, \
             patch.object(retrieve,'search_with_catalog_enum',return_value={}) as catalog, \
             patch('deliberation_context.build_deliberation_context',return_value={}):
            generate_answer.build_v3_retrieval_log('AUX_UNREGISTERED_DEFAULT',Path(directory)/'context.json',question_text='original question')
            vocabulary.assert_called_once_with('original question',ran_number=1)
            self.assertEqual(catalog.call_args.kwargs['ie_prefixes'],[])
            self.assertNotIn('not executed',str(catalog.call_args))

    def test_invalid_question_key_stops_before_client_or_retrieval(self):
        for key in ('../escape', '/absolute', '..', 'bad\\name', 'bad\nname', ''):
            with self.subTest(key=key), patch('qdrant_client.QdrantClient') as client, \
                    self.assertRaisesRegex(ValueError, '질문 식별자'):
                generate_answer.build_v3_retrieval_log(key, Path('unused.json'))
            client.assert_not_called()

    def test_context_publication_failure_preserves_existing_output(self):
        from common import atomic_io
        snapshot={'matched_features':[], 'activated_synonym_groups':[]}
        with tempfile.TemporaryDirectory(prefix='spectra-context-publication-') as directory, \
             patch('qdrant_client.QdrantClient'), \
             patch.object(retrieve,'build_vocab_snapshot',return_value=snapshot), \
             patch.object(retrieve,'search_with_catalog_enum',return_value={}), \
             patch('deliberation_context.build_deliberation_context',return_value={}):
            output=Path(directory)/'context.json'
            output.write_bytes(b'{"previous":true}\n')
            with patch.object(atomic_io.os,'fsync',side_effect=OSError('synthetic failure')), \
                    self.assertRaises(OSError):
                generate_answer.build_v3_retrieval_log('AUX_PUBLICATION_FAILURE',output)
            self.assertEqual(output.read_bytes(),b'{"previous":true}\n')
            self.assertEqual(list(Path(directory).iterdir()),[output])

if __name__=='__main__':unittest.main()
