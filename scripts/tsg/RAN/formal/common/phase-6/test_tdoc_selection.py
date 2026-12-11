"""실제 5WG의 03~07 진입점으로 단일 TDoc 선택·무변경·오류 범위를 검사한다.

Spec: docs/tsg/RAN/formal/RAN1/phase-6/design-spec/tdoc_vectordb_specs(Tdoc).md
Ontology: 회의·WG·tdocNumber의 동일성을 유지한다.
Cycle: 합성 DOCX·파싱 트리 → 실제 수집기와 CLI → 대상·resume·비대상 보존 검사.
배경: --limit와 특정 번호 선택을 구분하며 소유권 검사를 유지한다.
사용: python3 -B scripts/tsg/RAN/formal/common/phase-6/test_tdoc_selection.py
LLM·DB·네트워크·모델 호출: 없음. KG와 보충 자료 입력만 합성 값으로 대체한다.
"""
from __future__ import annotations

from contextlib import contextmanager, redirect_stderr, redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / '.git').exists())
FORMAL = ROOT / 'scripts/tsg/RAN/formal'
sys.path.insert(0, str(FORMAL / 'common'))
import tdoc_selection

FILES = ('03_parse_full_scope.py', '04_enhance_figures.py', '05_enhance_equations.py',
         '06_update_chunks.py', '07_rechunk_all.py')


@contextmanager
def actual_modules(wg):
    """WG별 파서 캐시를 분리하고 실제 진입점·공통 선택기를 읽는다."""
    directory = FORMAL / wg / 'phase-6/tdoc-parser'
    with patch.dict(sys.modules), patch.object(sys, 'path', [str(directory), *sys.path]), \
            patch.dict(os.environ, {'NEO4J_PASSWORD': '<synthetic-tdoc-password>'}):
        sys.modules.pop('parse_tdoc_lib', None)
        modules = []
        for filename in FILES:
            name = f'_tdoc_selection_{wg}_{filename[:2]}'
            spec = importlib.util.spec_from_file_location(name, directory / filename)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            modules.append(module)
        yield modules


def write_docx(path, title):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('word/document.xml',
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f'<w:body><w:p><w:r><w:t>Title: {title}</w:t></w:r></w:p></w:body></w:document>')


class Driver:
    def __init__(self, titles):
        self.titles, self.seen = titles, []

    @contextmanager
    def session(self):
        def run(query, mid, nums):
            self.seen.append((mid, tuple(nums)))
            return [dict(n=number, title=self.titles[number]) for number in nums if number in self.titles]
        yield SimpleNamespace(run=run)


class TdocSelectionTests(unittest.TestCase):
    def setUp(self):
        for target in ('socket.create_connection', 'socket.socket.connect'):
            guard = patch(target, side_effect=AssertionError('synthetic test: network forbidden'))
            guard.start()
            self.addCleanup(guard.stop)

    def test_shared_selector_retains_attachment_identity_and_normalizes_base_ids(self):
        for index in range(1, 6):
            wg, meeting = f'RAN{index}', f'RAN{index}#999-e'
            self.assertEqual(tdoc_selection.validate_scope(wg, f'r{index}_999001', meeting), f'R{index}-999001')
            attached = f'R{index}-999001_attach_S2-999002'
            self.assertEqual(tdoc_selection.validate_scope(wg, attached, meeting), attached)
            for number in (f'R{index}-999001/other', f'R{index}-999001%2fother', '', f'R{index}-text'):
                with self.subTest(wg=wg, number=number), self.assertRaises(tdoc_selection.TdocSelectionError):
                    tdoc_selection.validate_scope(wg, number, meeting)

    def test_all_cli_reject_ambiguous_or_foreign_scope_before_file_access(self):
        def unexpected(*args, **kwargs):
            raise AssertionError('invalid selection reached filesystem or service setup')
        for index in range(1, 6):
            wg, number = f'RAN{index}', f'R{index}-9990001'
            with actual_modules(wg) as modules:
                for module in modules:
                    raw = module.__file__.endswith(FILES[0])
                    flag = '--meetings' if raw else '--meeting'
                    meeting = f'TSGR{index}_999_e' if raw else f'{wg}#999-e'
                    other = 'RAN2' if index == 1 else 'RAN1'
                    wrong_meeting = f'TSGR{other[-1]}_999_e' if raw else f'{other}#999-e'
                    cases = [(['--tdoc', number]),
                             (['--tdoc', number, flag, meeting + ',' + meeting]),
                             (['--tdoc', f'R{other[-1]}-9990001', flag, meeting]),
                             (['--tdoc', number, flag, wrong_meeting]),
                             (['--tdoc', number, flag, '../' + meeting])]
                    if raw:
                        cases.append(['--tdoc', number, flag, meeting, '--test'])
                    for arguments in cases:
                        with self.subTest(wg=wg, file=Path(module.__file__).name, arguments=arguments), \
                                patch.object(module, 'get_parsed_base' if not raw else 'get_data_base', unexpected), \
                                patch.object(sys, 'argv', ['synthetic', *arguments]), \
                                redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
                            module.main()
                        self.assertEqual(result.exception.code, 2)

    def test_all_raw_collectors_keep_sibling_ownership_checks_and_only_write_selected_record(self):
        for index in range(1, 6):
            wg, a, b, c = f'RAN{index}', *(f'R{index}-999000{i}' for i in (1, 2, 3))
            with self.subTest(wg=wg), actual_modules(wg) as modules, tempfile.TemporaryDirectory() as temporary:
                module, root = modules[0], Path(temporary)
                folder = root / (f'TSGR{index}__999-Electronic' if index == 5 else f'TSGR{index}_999_e')
                docs, output = folder / 'Docs', root / 'parsed'
                write_docx(docs / a / f'{a}.docx', 'Selected beam report')
                (docs / b).mkdir()
                (docs / b / f'{a}.docx').write_bytes((docs / a / f'{a}.docx').read_bytes())
                write_docx(docs / c / f'{c}.docx', 'Other independent report')
                meeting = module.folder_to_meeting_id(folder.name, wg)
                other = output / meeting / c
                other.mkdir(parents=True)
                (other / 'documents.json').write_text('{"keep":true}')
                original = (other / 'documents.json').read_bytes()
                driver = Driver({a: 'Selected beam report', b: 'Unrelated liaison response', c: 'Other independent report'})
                # 보충 자료를 찾는 외부 입력 경계만 대체하며 일반 소유권 판정은 실제 구현을 실행한다.
                with patch('tdoc_supplement_vectors.validated_records', return_value=[]), \
                        patch.object(module.tdoc_copy_owner, 'sync_record', wraps=module.tdoc_copy_owner.sync_record) as sync, \
                        redirect_stdout(io.StringIO()):
                    tasks, skipped = module.collect_tasks([folder], output, driver, wg=wg, tdoc_filter=a)
                    self.assertEqual([task[1] for task in tasks], [a])
                    self.assertEqual(skipped, 0)
                    self.assertEqual([call.args[0] for call in sync.call_args_list], [output / meeting / a])
                    self.assertTrue(any(a in numbers and b in numbers for _, numbers in driver.seen))
                    sync.reset_mock()
                    for missing in (b, f'R{index}-9990099'):
                        with self.assertRaisesRegex(tdoc_selection.TdocSelectionError, 'Word 입력'):
                            module.collect_tasks([folder], output, driver, wg=wg, tdoc_filter=missing)
                    sync.assert_not_called()
                    selected = output / meeting / a
                    selected.mkdir(parents=True, exist_ok=True)
                    (selected / 'chunks.json').write_text('{}')
                    tasks, skipped = module.collect_tasks([folder], output, driver, wg=wg, resume=True, tdoc_filter=a)
                    self.assertEqual((tasks, skipped), ([], 1))
                    sync.assert_not_called()
                self.assertEqual((other / 'documents.json').read_bytes(), original)

    def test_raw_cli_passes_exact_id_and_preserves_completed_resume(self):
        for index in range(1, 6):
            wg, number = f'RAN{index}', f'R{index}-9990002'
            with self.subTest(wg=wg), actual_modules(wg) as modules, tempfile.TemporaryDirectory() as temporary:
                module, root = modules[0], Path(temporary)
                base, output = root / 'data', root / 'parsed'
                folder = base / (f'TSGR{index}__999-Electronic' if index == 5 else f'TSGR{index}_999_e')
                write_docx(folder / 'Docs' / number / f'{number}.docx', 'Selected report')
                meeting = module.folder_to_meeting_id(folder.name, wg)
                selected = output / meeting / number
                selected.mkdir(parents=True)
                (selected / 'chunks.json').write_text('{}')
                class Resolver:
                    def __init__(self, **kwargs):
                        self._connected, self._driver = False, Driver({number: 'Selected report'})
                    def connect(self):
                        self._connected = True
                    def close(self):
                        self._connected = False
                with patch.object(module, 'get_data_base', return_value=base), \
                        patch.object(module, 'get_output_base', return_value=output), \
                        patch.object(module, 'MetadataResolver', Resolver), \
                        patch.object(module.credentials, 'neo4j_auth', return_value=('synthetic', 'synthetic')), \
                        patch.object(module, 'get_neo4j_uri', return_value='bolt://localhost:1'), \
                        patch.object(module, 'run_parallel_parsing', side_effect=AssertionError('completed selected input must not run workers')), \
                        patch.object(sys, 'argv', ['synthetic', '--meetings', folder.name, '--tdoc', number,
                                                   '--limit', '1', '--resume']), redirect_stdout(io.StringIO()):
                    self.assertIsNone(module.main())

    def test_postprocessors_without_selection_preserve_multi_document_scope(self):
        for index in range(1, 6):
            wg, numbers = f'RAN{index}', [f'R{index}-999000{i}' for i in (1, 2)]
            with actual_modules(wg) as modules, tempfile.TemporaryDirectory() as temporary:
                base, meeting = Path(temporary), f'{wg}#999-e'
                for number in numbers:
                    folder = base / meeting / number
                    (folder / 'figures').mkdir(parents=True)
                    (folder / 'chunks.json').write_text('{}')
                    (folder / 'figures/index.json').write_text('{"figures":[]}')
                for stage, module in enumerate(modules[1:], 4):
                    args = (base, base) if stage in (4, 5) else (base,)
                    result = module.collect_tasks(*args, wg=wg, meeting_filter=meeting)
                    tasks = result if stage == 7 else result[0]
                    with self.subTest(wg=wg, stage=stage):
                        self.assertEqual([task[2] for task in tasks], numbers)

    def test_all_postprocessors_filter_before_resume_or_metadata_reads(self):
        for index in range(1, 6):
            wg, number = f'RAN{index}', f'R{index}-9990001'
            with actual_modules(wg) as modules, tempfile.TemporaryDirectory() as temporary:
                base, meeting = Path(temporary), f'{wg}#999-e'
                selected, other = base / meeting / number, base / meeting / f'R{index}-9990002'
                for directory in (selected, other):
                    (directory / 'figures').mkdir(parents=True)
                    (directory / 'chunks.json').write_text('{}')
                    (directory / 'equations.json').write_text('{"equations":[]}')
                    (directory / 'figures/index.json').write_text('{"figures":[]}')
                other_before = {p.relative_to(other): p.read_bytes() for p in other.rglob('*') if p.is_file()}
                real_open = Path.open
                def guarded_open(path, *args, **kwargs):
                    if path == other or other in path.parents:
                        raise AssertionError('unselected document content was accessed')
                    return real_open(path, *args, **kwargs)
                for stage, module in enumerate(modules[1:], 4):
                    arguments = (base, base) if stage in (4, 5) else (base,)
                    options = dict(wg=wg, meeting_filter=meeting, tdoc_filter=number)
                    if stage == 7:
                        options['force'] = True
                    with self.subTest(wg=wg, stage=stage), patch.object(Path, 'open', guarded_open):
                        result = module.collect_tasks(*arguments, **options)
                    tasks = result if stage == 7 else result[0]
                    self.assertEqual([task[2] for task in tasks], [number])
                    if stage != 7:
                        options['resume'] = True
                    with patch.object(Path, 'open', guarded_open):
                        module.collect_tasks(*arguments, **options)
                    with self.assertRaisesRegex(tdoc_selection.TdocSelectionError, '파싱 폴더'):
                        module.collect_tasks(*arguments, **{**options, 'tdoc_filter': f'R{index}-9990099'})
                    (selected / 'chunks.json').unlink()
                    with self.assertRaisesRegex(tdoc_selection.TdocSelectionError, 'chunks.json'):
                        module.collect_tasks(*arguments, **options)
                    (selected / 'chunks.json').write_text('{}')
                self.assertEqual({p.relative_to(other): p.read_bytes() for p in other.rglob('*') if p.is_file()}, other_before)

    def test_selected_document_without_figures_and_completed_resume_are_successful_noops(self):
        for index in range(1, 6):
            wg, number = f'RAN{index}', f'R{index}-9990001'
            with actual_modules(wg) as modules, tempfile.TemporaryDirectory() as temporary:
                base, meeting = Path(temporary), f'{wg}#999-e'
                selected = base / meeting / number
                selected.mkdir(parents=True)
                (selected / 'chunks.json').write_text(json.dumps(dict(chunk_version='3.0',
                    enhanced_version='2.0', enhancement_inputs={'figures': None, 'equations': None})))
                self.assertEqual(modules[1].collect_tasks(base, base, wg=wg, meeting_filter=meeting,
                                                        tdoc_filter=number), ([], 0, 1))
                (selected / 'equations.json').write_text('{"enhanced":true,"equations":[]}')
                self.assertEqual(modules[2].collect_tasks(base, base, wg=wg, meeting_filter=meeting,
                                                        resume=True, tdoc_filter=number), ([], 1))
                (selected / 'equations.json').unlink()
                self.assertEqual(modules[3].collect_tasks(base, wg=wg, meeting_filter=meeting,
                                                        resume=True, tdoc_filter=number), ([], 1))
                self.assertEqual(modules[4].collect_tasks(base, wg=wg, meeting_filter=meeting,
                                                        tdoc_filter=number), [])
                # 실제 CLI가 선택 옵션을 수집기에 넘기며 완료된 한 문서만 보고 정상 종료한다.
                for module in (modules[1], modules[3], modules[4]):
                    options = ['--meeting', meeting, '--tdoc', number]
                    if module is modules[3]:
                        options.append('--resume')
                    with self.subTest(wg=wg, stage=Path(module.__file__).name), \
                            patch.object(module, 'get_parsed_base', return_value=base), \
                            patch.object(sys, 'argv', ['synthetic', *options]), redirect_stdout(io.StringIO()):
                        self.assertIsNone(module.main())

    def test_ran5_word_supplements_use_the_same_exact_selection_and_resume_boundary(self):
        with actual_modules('RAN5') as modules, tempfile.TemporaryDirectory() as temporary:
            module, root = modules[0], Path(temporary)
            folder, output = root / 'TSGR5__999-Electronic', root / 'parsed'
            (folder / 'Docs').mkdir(parents=True)
            number, other = 'R5-9990001', 'R5-9990002'
            # 실제 보충 엔진을 유지하고 원문 등록부·회의 메타데이터 조회만 대체한다.
            rows = [dict(path=f'{n}.docx', target=n) for n in (number, other)]
            with patch('tdoc_supplement_vectors.validated_records', return_value=rows), \
                    patch('tdoc_supplement_vectors.meeting_number', return_value='RAN5#999-e'), \
                    redirect_stdout(io.StringIO()):
                tasks, skipped = module.collect_tasks([folder], output, Driver({}), wg='RAN5', tdoc_filter=number)
                self.assertEqual([task[1] for task in tasks], [number])
                self.assertEqual(skipped, 0)
                selected = output / 'RAN5#999-e' / number
                selected.mkdir(parents=True)
                (selected / 'chunks.json').write_text('{}')
                self.assertEqual(module.collect_tasks([folder], output, Driver({}), wg='RAN5',
                                                     resume=True, tdoc_filter=number), ([], 1))
                self.assertFalse((output / 'RAN5#999-e' / other).exists())


if __name__ == '__main__':
    unittest.main()
