#!/usr/bin/env python3
"""test_ftp_listing.py — 공식 목록 구조·하위 경로·동일 회의의 빈 폴더 별칭을 검증한다.

Spec: docs/common/process/internal_deployment_readiness.md 작업 3.
Ontology: 동일 회의를 가리키는 공식 폴더명과 원본 수집 목록의 완전성.
Cycle: 5개 WG의 최초 수집, 다운로드, 입력 파일 준비.
배경: 없는 폴더의 403과 slash 없는 실재 폴더를 구분하는 경계 검사.
사용: python3 -B -m unittest discover -s scripts/common/bootstrap -p test_ftp_listing.py
LLM 호출: 없음. HTTP와 DB를 사용하지 않는다.
"""
import gzip
import html
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import re
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import quote

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common/common"))
import ftp_listing as listing
import download_meetings as downloads
import test_download_meetings as download_fixtures


def page(url, entries):
    text = '<title>Directory Listing ' + html.escape(url.removeprefix('https://www.3gpp.org').rstrip('/')) + '</title><table><tbody>'
    for name, kind in entries:
        extension = '' if kind == 'directory' else Path(name).suffix
        text += '<tr><td><input type="checkbox" class="downloadInput" value="' + html.escape(name, quote=True) + '"></td><td><img src="/ftp/geticon.axd?file=' + extension + '"></td><td><a href="' + quote(name, safe='') + '">' + html.escape(name) + '</a></td><td>2026/10/27</td><td>' + ('' if kind == 'directory' else '1 KB') + '</td></tr>'
    return text + '</tbody></table><p>' + str(len(entries)) + ' items.</p>' + '<script>function download(){filesToDownload.push(filesInputs[i].value);fetch(location.pathname + "?download=multiple", {method: "POST", body: JSON.stringify(filesToDownload)});}</script>'


class ParserTests(unittest.TestCase):
    base = 'https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/TSGR2_109/'

    def test_slashless_directory_and_extensionless_file_use_actual_metadata(self):
        entries = listing.parse_listing(page(self.base, [('Archive', 'directory'), ('README', 'file')]), self.base)
        self.assertEqual([x['kind'] for x in entries], ['directory', 'file'])
        self.assertEqual(entries[0]['url'], self.base + 'Archive')

    def test_title_table_footer_count_and_icon_are_required(self):
        good = page(self.base, [('Docs', 'directory')])
        variants = [good.replace('Directory Listing', 'Login'), good.replace('1 items.', '2 items.'),
                    good.replace('<p>1 items.</p>', ''), good.replace('</table>', '</table><table></table>'),
                    good.replace('geticon.axd', 'unknown.axd'), good.replace('?file=', '?other='),
                    good.replace('</p>', '</p><p>1 items.</p>'), good.replace('/TSGR2_109', '/TSGR2_111')]
        for body in variants:
            with self.subTest(body=body[:80]), self.assertRaises(ValueError):
                listing.parse_listing(body, self.base)

    def test_own_direct_child_and_filename_identity_are_required(self):
        good = page(self.base, [('a.zip', 'file')])
        hrefs = ['../a.zip', './a.zip', '/ftp/tsg_ran/WG2_RL2/TSGR2_111/a.zip',
                 'https://attacker.example/a.zip', 'https://www.3gpp.org.evil.example/a.zip',
                 'a.zip?download=1', 'a.zip#fragment', 'sub/a.zip', '%2e%2e/a.zip',
                 'sub%2Fa.zip', 'sub%5Ca.zip', 'a%00.zip', 'a%0a.zip']
        for href in hrefs:
            with self.subTest(href=href), self.assertRaises(ValueError):
                listing.parse_listing(good.replace('href="a.zip"', 'href="' + href + '"'), self.base)
        with self.assertRaises(ValueError):
            listing.parse_listing(good.replace('>a.zip<', '>wrong.zip<'), self.base)

    def test_duplicate_items_and_conflicting_file_metadata_are_rejected(self):
        for body in (page(self.base, [('a.zip', 'file'), ('a.zip', 'file')]),
                     page(self.base, [('a.zip', 'file')]).replace('1 KB', ''),
                     page(self.base, [('a.zip', 'file')]).replace('1 KB', '-'),
                     page(self.base, [('a.zip/', 'file')])):
            with self.assertRaises(ValueError):
                listing.parse_listing(body, self.base)

    def test_empty_complete_directory_is_distinct_from_missing_html(self):
        self.assertEqual(listing.parse_listing(page(self.base, []), self.base), [])
        with self.assertRaises(ValueError):
            listing.parse_listing('<html><title>403 - Forbidden</title></html>', self.base)

    def test_del_and_literal_percent_names_have_distinct_reversible_local_names(self):
        base = self.base + 'Docs'
        names = ['a\x7f.zip', 'a%7F.zip', 'a%257F.zip', 'caf\u00e9.zip', 'cafe\u0301.zip']
        entries = listing.parse_listing(page(base, [(n, 'file') for n in names]), base)
        self.assertEqual([e['name'] for e in entries], ['a%7F.zip', 'a%257F.zip', 'a%25257F.zip', *names[-2:]])
        for remote, entry in zip(names, entries):
            self.assertEqual(listing.remote_file_name(entry['name']), remote)
            self.assertEqual(listing.local_file_name(listing.remote_file_name(entry['name'])), entry['name'])
        self.assertEqual(entries[0]['source_transport']['selection'], [names[0]])
        self.assertNotIn('source_transport', entries[1])

    def test_del_requires_exact_official_docs_file_and_inline_selection_contract(self):
        for base, body in ((self.base + 'Report', page(self.base + 'Report', [('a\x7f.zip', 'file')])),
                           (self.base + 'Docs', page(self.base + 'Docs', [('a\x7f.zip', 'directory')])),
                           (self.base + 'Docs', page(self.base + 'Docs', [('a\x7f.txt', 'file')])),
                           (self.base + 'Docs', re.sub('<script>.*?</script>', '', page(self.base + 'Docs', [('a\x7f.zip', 'file')])))):
            with self.subTest(base=base, body=body[-120:]), self.assertRaises(ValueError):
                listing.parse_listing(body, base)
        for name in ['a\x00.zip', 'a\n.zip', '..', 'a/b.zip', 'a\\b.zip']:
            with self.subTest(name=repr(name)), self.assertRaises(ValueError):
                listing.parse_listing(page(self.base + 'Docs', [(name, 'file')]), self.base + 'Docs')
        for value in ['a%7f.zip', 'a%00.zip', 'a%.zip']:
            with self.assertRaises(ValueError):
                listing.remote_file_name(value)

    def test_encoded_directory_controls_and_nonchild_names_remain_rejected(self):
        for name in ['a\x7f', 'a\x00', 'a\n', 'sub/file', '..', 'sub\\file']:
            with self.subTest(name=repr(name)), self.assertRaises(ValueError):
                listing.parse_listing(page(self.base, [(name, 'directory')]), self.base)

    def test_del_checkbox_must_select_the_exact_advertised_remote_name(self):
        base = self.base + 'Docs'
        good = page(base, [('a\x7f.zip', 'file')])
        for body in [good.replace('value="a\x7f.zip"', 'value="other.zip"'),
                     good.replace('class="downloadInput"', 'class="other"'),
                     good.replace('type="checkbox"', 'type="text"')]:
            with self.assertRaisesRegex(ValueError, 'checkbox'):
                listing.parse_listing(body, base)


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def module(self, wg):
        script = downloads.axis.tree_path('scripts', wg=wg, phase=0, root=ROOT) / 'meetings/collect_urls.py'
        spec = importlib.util.spec_from_file_location('_listing_' + wg, script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.OUTPUT_FILE = self.root / wg / 'urls/urls_aria2.txt'
        module.MEETING_LIST_FILE = self.root / wg / 'meeting_list.txt'
        module.MEETING_LIST_FILE.parent.mkdir(parents=True, exist_ok=True)
        module.MEETING_LIST_FILE.write_text(f'TSGR{wg[-1]}_123\n')
        module.BASE_DIR = 'source'
        return module

    def test_all_five_collectors_recurse_slashless_folders_and_ignore_unadvertised(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                module = self.module(wg)
                base = module.BASE_URL + f'TSGR{wg[-1]}_123/'
                bodies = {base: page(base, [('Docs', 'directory')]),
                          base + 'Docs': page(base + 'Docs', [('History', 'directory')]),
                          base + 'Docs/History': page(base + 'Docs/History', [('a.zip', 'file')])}
                called = []
                def fetch(url):
                    called.append(url)
                    return bodies[url], None
                with patch.object(module, 'fetch_directory_listing', side_effect=fetch), patch.object(module.time, 'sleep'):
                    self.assertEqual(module.main(), 0)
                lines = module.OUTPUT_FILE.read_text().splitlines()
                self.assertEqual(lines[0], base + 'Docs/History/a.zip')
                self.assertEqual(len(lines), 3)
                self.assertNotIn(base + 'Report', called)
                self.assertEqual(len(json.loads((module.OUTPUT_FILE.parent / 'listing_manifest.json').read_text())['pages']), 3)

    def test_advertised_403_404_and_malformed_listing_never_publish_partial_urls(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            module = self.module(wg)
            base = module.BASE_URL + f'TSGR{wg[-1]}_123/'
            for problem in ((None, 'HTTP 403'), (None, None), ('<html>changed</html>', None)):
                with self.subTest(wg=wg, problem=problem):
                    bodies = {base: (page(base, [('Docs', 'directory')]), None), base + 'Docs': problem}
                    with patch.object(module, 'fetch_directory_listing', side_effect=lambda url: bodies[url]), patch.object(module.time, 'sleep'):
                        self.assertEqual(module.main(), 1)
                    self.assertFalse(module.OUTPUT_FILE.exists())

    def test_fetch_rejects_cross_directory_redirect_without_waiving_http_errors(self):
        module = self.module('RAN2')
        response = SimpleNamespace(status_code=200, url=module.BASE_URL + 'different', content=b'HTML')
        with patch.object(module.requests, 'get', return_value=response):
            body, error = module.fetch_directory_listing(module.BASE_URL + 'TSGR2_123/')
        self.assertIsNone(body)
        self.assertIn('redirect', error)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = download_fixtures.DownloadTests(methodName='runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f = self.fixture

    def verify(self, jobs=None):
        return downloads.scope_contract(self.f.root, 'RAN1', self.f.source, jobs or [self.f.job])

    def test_download_requires_exact_official_file_closure_and_not_directory_html(self):
        self.assertEqual(self.verify()['official_inventory']['official_file_count'], 1)
        for jobs in ([], [{**self.f.job, 'url': self.f.job['url'].replace('a.zip', 'History'),
                          'path': self.f.job['path'].replace('a.zip', 'History')}],
                     [self.f.job, {**self.f.job, 'url': self.f.job['url'].replace('a.zip', 'b.zip'),
                                   'path': self.f.job['path'].replace('a.zip', 'b.zip')}]):
            with self.assertRaises(ValueError):
                downloads.scope_contract(self.f.root, 'RAN1', self.f.source, jobs)

    def test_raw_html_mutation_and_scope_or_url_mutation_are_rejected(self):
        raw = next((self.f.logs / 'listing-pages').glob('*.gz'))
        original = raw.read_bytes()
        raw.write_bytes(gzip.compress(b'changed', mtime=0))
        with self.assertRaisesRegex(ValueError, 'SHA'):
            self.verify()
        raw.write_bytes(original)
        path = self.f.logs / 'urls_aria2.txt'
        path.write_text(path.read_text() + '\n')
        with self.assertRaisesRegex(ValueError, 'SHA'):
            self.verify()

    def test_manifest_snapshot_cannot_certify_a_later_generation(self):
        path = self.f.logs / 'listing_manifest.json'
        original = path.read_bytes()
        read_bytes, read_text = Path.read_bytes, Path.read_text
        replaced = False
        def replace_after_read(target, reader, *args, **kwargs):
            nonlocal replaced
            value = reader(target, *args, **kwargs)
            if target == path and not replaced:
                replaced = True
                target.write_bytes(original + b'\n')
            return value
        with patch.object(Path, 'read_bytes', lambda target: replace_after_read(target, read_bytes)), \
                patch.object(Path, 'read_text', lambda target, *a, **k: replace_after_read(target, read_text, *a, **k)):
            with self.assertRaisesRegex(ValueError, '검증 중.*바뀜'):
                self.verify()

    def test_only_empty_same_canonical_selected_alias_can_be_represented(self):
        names = ['TSGR1_123', 'TSGR1_123-e']
        self.f.meetings.write_text('\n'.join(names) + '\n')
        self.f.scope.write_text(json.dumps({'wgs': ['RAN1'], 'meetings': {'RAN1': names},
            'written': {self.f.meetings.relative_to(self.f.root).as_posix(): downloads.sha256(self.f.meetings)}}))
        job = {k: v.replace('TSGR1_123/', 'TSGR1_123-e/') for k, v in self.f.job.items()}
        self.f.inventory([job])
        contract = self.verify([job])
        alias = contract['official_inventory']['placeholder_aliases']['TSGR1_123']
        self.assertEqual(alias['canonical_meeting'], 'RAN1#123')
        self.assertEqual(alias['represented_by'], ['TSGR1_123-e'])
        names[0] = 'TSGR1_124'
        self.f.meetings.write_text('\n'.join(names) + '\n')
        self.f.scope.write_text(json.dumps({'wgs': ['RAN1'], 'meetings': {'RAN1': names},
            'written': {self.f.meetings.relative_to(self.f.root).as_posix(): downloads.sha256(self.f.meetings)}}))
        self.f.inventory([job])
        with self.assertRaisesRegex(ValueError, '동일 정본'):
            self.verify([job])

    def test_missing_or_orphan_advertised_page_is_rejected(self):
        path = self.f.logs / 'listing_manifest.json'
        original = json.loads(path.read_text())
        bad = {**original, 'pages': original['pages'][:1]}
        path.write_text(json.dumps(bad))
        with self.assertRaisesRegex(ValueError, '누락'):
            self.verify()
        original['pages'].append({**original['pages'][0], 'url': original['pages'][0]['url'] + 'other'})
        path.write_text(json.dumps(original))
        with self.assertRaises(ValueError):
            self.verify()

    def advertised_empty_alias(self, populated='TSGR1_123-e'):
        names = ['TSGR1_123', populated]
        self.f.meetings.write_text('\n'.join(names) + '\n')
        self.f.scope.write_text(json.dumps({'wgs': ['RAN1'], 'meetings': {'RAN1': names},
            'written': {self.f.meetings.relative_to(self.f.root).as_posix(): downloads.sha256(self.f.meetings)}}))
        job = {key: value.replace('TSGR1_123/', populated + '/') for key, value in self.f.job.items()}
        self.f.inventory([job])
        manifest_path = self.f.logs / 'listing_manifest.json'
        manifest = json.loads(manifest_path.read_text())
        base = downloads.axis.ftp_url('RAN1', trailing_slash=True) + names[0] + '/'
        manifest['pages'] = [row for row in manifest['pages']
                             if listing.directory_url(row['url']) != listing.directory_url(base)]
        for url, entries in ((base, [('Docs', 'directory'), ('Report', 'directory')]),
                             (base + 'Docs', []),
                             (base + 'Report', [('Archive', 'directory')]),
                             (base + 'Report/Archive', [])):
            body = page(url, entries)
            manifest['pages'].append(listing.save_page(self.f.logs, url, body,
                                                       listing.parse_listing(body, url)))
        manifest_path.write_text(json.dumps(manifest))
        return job

    def test_advertised_empty_complete_closure_requires_populated_same_identity(self):
        job = self.advertised_empty_alias()
        inventory = self.verify([job])['official_inventory']
        alias = inventory['placeholder_aliases']['TSGR1_123']
        self.assertEqual(alias['canonical_meeting'], 'RAN1#123')
        self.assertEqual(alias['represented_by'], ['TSGR1_123-e'])
        self.assertEqual(inventory['official_file_count'], 1)
        self.assertEqual(inventory['verified_page_count'], 6)

    def test_advertised_empty_without_same_identity_populated_source_is_rejected(self):
        job = self.advertised_empty_alias(populated='TSGR1_124-e')
        with self.assertRaisesRegex(ValueError, '동일 정본'):
            self.verify([job])

    def test_advertised_empty_missing_descendant_is_still_rejected(self):
        job = self.advertised_empty_alias()
        manifest_path = self.f.logs / 'listing_manifest.json'
        manifest = json.loads(manifest_path.read_text())
        manifest['pages'] = [row for row in manifest['pages']
                             if not row['url'].endswith('/Report/Archive')]
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, '누락'):
            self.verify([job])

    def test_html_error_or_directory_cannot_be_promoted_as_extensionless_source(self):
        target = self.f.root / 'response'
        for body in (b'<html><title>Directory Listing /ftp/test</title></html>',
                     b'<!DOCTYPE html><html>Access denied</html>',
                     b'<?xml version="1.0"?><html>Forbidden</html>'):
            target.write_bytes(body)
            with self.assertRaises(ValueError):
                downloads.validate_archive(target, 'History')
        target.write_bytes(b'<html><title>Published meeting note</title></html>')
        self.assertEqual(downloads.validate_archive(target, 'meeting.html'), 'http-length-and-sha256')
        target.write_bytes(b'Genuine extensionless public note')
        self.assertEqual(downloads.validate_archive(target, 'README'), 'http-length-and-sha256')

    def test_http_html_mime_mismatch_never_promotes(self):
        response = download_fixtures.Response(b'payload')
        response.headers['Content-Type'] = 'text/html; charset=utf-8'
        with self.assertRaisesRegex(ValueError, 'HTML'):
            self.f.download(getter=lambda *a, **kw: response)
        self.assertFalse((self.f.root / self.f.job['path']).exists())

    def test_final_response_identity_is_required_even_for_a_valid_zip(self):
        for final in ('https://attacker.example/unrelated.zip',
                      self.f.job['url'].replace('WG1_RL1', 'WG2_RL2'),
                      self.f.job['url'].replace('a.zip', 'b.zip')):
            called = []
            def getter(url, **kwargs):
                called.append(kwargs)
                return download_fixtures.Response(self.f.payload, url=final)
            with self.subTest(final=final), self.assertRaisesRegex(ValueError, '최종 HTTP'):
                self.f.download(getter=getter)
            self.assertEqual(called[0]['allow_redirects'], False)
            self.assertFalse((self.f.root / self.f.job['path']).exists())

    def test_changed_inventory_during_download_never_completes_the_batch(self):
        def getter(*args, **kwargs):
            path = self.f.logs / 'listing_manifest.json'
            document = json.loads(path.read_text())
            document['meeting_list_sha256'] = '0' * 64
            path.write_text(json.dumps(document))
            return download_fixtures.Response(self.f.payload, url=args[0])
        with self.assertRaisesRegex(ValueError, 'SHA'):
            downloads.download(self.f.root, 'RAN1', workers=1, getter=getter)
        self.assertFalse(json.loads((self.f.logs / 'downloads.json').read_text())['complete'])

    def test_alias_does_not_waive_the_existing_real_meeting_input_preflight(self):
        import prepare_inputs as prep
        names = ['TSGR1_123', 'TSGR1_123-e']
        self.f.meetings.write_text('\n'.join(names) + '\n')
        self.f.scope.write_text(json.dumps({'wgs': ['RAN1'], 'meetings': {'RAN1': names},
            'written': {self.f.meetings.relative_to(self.f.root).as_posix(): downloads.sha256(self.f.meetings)}}))
        job = {k: v.replace('TSGR1_123/', 'TSGR1_123-e/') for k, v in self.f.job.items()}
        self.f.inventory([job])
        derived = downloads.axis.tree_path('corpus', wg='RAN1', doc_type='meetings', slot='derived', root=self.f.root)
        (derived / names[1]).mkdir(parents=True)
        called = []
        class Worker:
            def __init__(self, config, unused, meeting_id, dry_run, ftp_folder):
                self._meeting_id, self._ftp_folder, self._dry_run = meeting_id, ftp_folder, dry_run
                called.append(ftp_folder)
            def _prepare_input_files(self):
                return False
        module = SimpleNamespace(normalize_meeting_id=lambda name, wg: wg + '#' + re.search(r'\d+$', name.removesuffix('-e')).group(),
                                 MeetingPipeline=Worker)
        with self.assertRaisesRegex(ValueError, '사전 검사 실패'):
            prep._prepare_meeting_files(self.f.root, 'RAN1', module)
        self.assertEqual(called, ['TSGR1_123-e'])


if __name__ == '__main__':
    unittest.main()
