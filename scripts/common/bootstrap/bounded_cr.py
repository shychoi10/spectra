#!/usr/bin/env python3
"""Build explicitly selected official CR packs with the native WG readers.

Spec: docs/common/process/internal_install_guide.md, independent material builds.
Ontology: source-owned CR/CRPack identities, form evidence and cross-spec hubs.
Cycle: exact HTTPS pack -> native Phase-4 metadata -> SHACL -> KG -> native
Phase-8 changed-body chunks -> local vectors -> selected-population CQ.
The selected_CR_document_and_body_evidence profile uses the pack and CR forms;
TS section reconciliation and meeting decisions retain their full-build gates.
LLM calls: none. Embedding/search use the registered local encoder.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict
import functools
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bounded_scope as bs
import bounded_spec_sources as sources
import stage_graph as sg
from bootstrap_runtime import Refused, file_hash, file_manifest, relative_file, require_inherited_lock
from bounded_spec_sources import all_files, load_module, require, run_cli, save_json

ROOT = sg.PROJECT_ROOT
sys.path.insert(0, str(ROOT / 'scripts/common'))
from common.atomic_io import copy_file_atomic, publish_json_set
from common.service_endpoints import QDRANT_URL, neo4j_uri

WGS = tuple(f'RAN{n}' for n in range(1, 6))
ACTIONS = ('preflight', 'urls', 'download', 'transform', 'parse', 'jsonld', 'shacl',
           'provision', 'load', 'chunks', 'embed', 'cq')
PROFILE = 'selected_CR_document_and_body_evidence'
# Bounds cover the explicitly selected packs in one WG, including nested ZIPs.
MAX_SOURCE_BYTES = 64 * 1024 * 1024
MAX_EXPANDED_BYTES = 256 * 1024 * 1024
MAX_DOCX_BYTES = 32 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 10000
MAX_ARCHIVE_DEPTH = 10


def selected_wg(scope: dict, wg: str | None) -> str:
    bs.validate_selection(scope)
    require(scope['selection']['data_kinds'] == ['CR'], 'CR 단독 선택 계약을 사용한다')
    if wg is None and len(scope['wgs']) == 1:
        wg = scope['wgs'][0]
    require(wg in WGS and wg in scope['wgs'], '선택 CR의 WG를 명시한다')
    return wg


def selected_packs(scope: dict, wg: str) -> list[dict]:
    selected_wg(scope, wg)
    result = [{**row, 'pack_id': bs.cr_pack_identity(row['url']), 'release': f"Rel-{row['release']}"}
              for row in scope['selection']['cr_packs'] if row['wg'] == wg]
    # Neo4j's native CRPack identity is the RP number, so two URLs must not
    # claim that identity; one official archive can be selected for two releases.
    by_id = {}
    for row in result:
        require(row['pack_id'] not in by_id or by_id[row['pack_id']] == row['url'],
                '같은 CR 팩 번호에 서로 다른 공식 URL을 지정했다')
        by_id[row['pack_id']] = row['url']
    return result


def paths(root: Path, scope: dict, wg: str | None = None) -> dict[str, Path]:
    wg = selected_wg(scope, wg)
    return {'source': sg.axis.tree_path('corpus', wg=wg, doc_type='change-requests', slot='source', root=root),
            'derived': sg.axis.tree_path('corpus', wg=wg, doc_type='change-requests', slot='derived', root=root),
            'parsed': root / f'ontology/output/tsg/RAN/formal/parsed_cr/{wg}',
            'instances': sg.axis.tree_path('ontology_instances', wg=wg, phase=4, root=root),
            'chunks': root / f'vectordb/parsed/cr/{wg}',
            'work': bs.material_work_dir(root, scope, wg, 'CR')}


def pack_directory(base: Path, row: dict) -> Path:
    return base / row['release'] / 'TSG' / row['pack_id']


def expected_jobs(root: Path, scope: dict, wg: str) -> list[dict]:
    return [{'url': row['url'], 'path': relative_file(root,
                pack_directory(paths(root, scope, wg)['source'], row).with_suffix('.zip'))}
            for row in selected_packs(scope, wg)]


def _inventory(root: Path, base: Path) -> dict[str, str]:
    return file_manifest(root, all_files(root, base))


def _manifest(root: Path, scope: dict, wg: str, name: str, files, **extra) -> dict:
    document = {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg, 'kind': 'CR',
                'packs': selected_packs(scope, wg), 'files': file_manifest(root, files), **extra}
    save_json(root, paths(root, scope, wg)['work'] / name, document)
    return document


def _read_manifest(root: Path, scope: dict, wg: str, name: str) -> dict:
    document = bs.validate_manifest(root, scope, paths(root, scope, wg)['work'] / name)
    require(document.get('wg') == wg and document.get('kind') == 'CR'
            and document.get('packs') == selected_packs(scope, wg), 'CR manifest의 팩·Release 선택이 다르다')
    return document


def require_default_write_targets(root: Path, wg: str) -> None:
    """Keep the bounded native writer outside Phase-11's target overrides.

    The native CR loaders read these selectors at import time, including from
    the root .env. A bounded build owns only the fixed WG collection on the
    provisioned local service; Phase-11 selects its targets in a separate run.
    Inspect key presence without loading values into the process environment.
    """
    sources.require_local_neo4j_target(root, wg)
    from dotenv import dotenv_values
    target = root / '.env'
    relative_file(root, target)
    file_keys = dotenv_values(target, interpolate=False).keys() if target.exists() else ()
    selectors = ('SPECTRA_UPDATE_WG', 'SPECTRA_CR_COLLECTION')
    require(not any(name in os.environ or name in file_keys for name in selectors),
            '제한 CR 구축은 Phase-11 대상 override를 해제한 기본 환경에서 실행한다')


def preflight(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    require_default_write_targets(root, wg)
    for directory in paths(root, scope, wg).values():
        relative_file(root, directory)
    selected_packs(scope, wg)
    # Native source adjudication ledgers refer to meetings, which are a separate
    # input population. Refuse them rather than silently overlaying a pack-only CR.
    for other in WGS:
        directory = sg.axis.tree_path('ontology_input', wg=other, doc_type='meetings', root=root)
        for filename in ('tdoc_source_supplements.json', 'tdoc_source_identity_corrections.json',
                         'tdoc_source_classifications.json', 'tdoc_body_source_metadata.json'):
            target = directory / filename
            relative_file(root, target)
            require(not target.exists(), 'CR 팩 단독 구축은 회의 기반 신원·본문 보조 입력과 별도로 시작한다')
    return {'scope_digest': bs.selection_digest(scope), 'profile': PROFILE,
            'packs': len(selected_packs(scope, wg)), 'full_corpus_CQ_executed': False,
            'limits': {'source_bytes': MAX_SOURCE_BYTES, 'expanded_bytes': MAX_EXPANDED_BYTES,
                       'archive_members': MAX_ARCHIVE_MEMBERS, 'nested_depth': MAX_ARCHIVE_DEPTH}}


def urls(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    preflight(root, scope, wg)
    document = {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg, 'kind': 'CR',
                'packs': selected_packs(scope, wg), 'jobs': expected_jobs(root, scope, wg),
                'selection_source': 'explicit_official_CR_pack_URL_and_requested_Release'}
    save_json(root, paths(root, scope, wg)['work'] / 'urls.json', document)
    return {'packs': len(document['jobs']), 'selection_source': document['selection_source']}


def verified_urls(root: Path, scope: dict, wg: str) -> list[dict]:
    target = paths(root, scope, wg)['work'] / 'urls.json'
    relative_file(root, target)
    document = json.loads(target.read_text())
    require(document == {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg, 'kind': 'CR',
            'packs': selected_packs(scope, wg), 'jobs': expected_jobs(root, scope, wg),
            'selection_source': 'explicit_official_CR_pack_URL_and_requested_Release'},
            'CR 공식 URL 계획이 고정한 선택과 다르다')
    return document['jobs']


def _zip_members(archive, *, byte_limit: int, budget: dict | None = None):
    """Validate decoded native member names before any archive extraction."""
    import zip_names
    entries = zip_names.members(archive)
    require(entries, '빈 CR ZIP은 사용하지 않는다')
    names, files = set(), set()
    for entry in entries:
        name = entry.filename
        path = PurePosixPath(name)
        mode = entry.external_attr >> 16
        require(name and '\\' not in name and not path.is_absolute() and '..' not in path.parts
                and not any(ord(c) < 32 or ord(c) == 127 for c in name + entry.orig_filename)
                and not re.match(r'^[A-Za-z]:', name) and name.rstrip('/') not in ('', '.')
                and not stat.S_ISLNK(mode) and not (entry.flag_bits & 1)
                and (not stat.S_IFMT(mode) or stat.S_ISREG(mode) or stat.S_ISDIR(mode))
                and entry.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED,
                                             zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA),
                'CR ZIP의 경로·링크·암호화·압축 형식이 안전한 선택 범위를 벗어났다')
        normal = path.as_posix().rstrip('/')
        require(normal not in names and not any(parent.as_posix() in files for parent in path.parents),
                'CR ZIP에 중복 이름 또는 파일·디렉터리 충돌이 있다')
        require(not (not entry.is_dir() and any(value.startswith(normal + '/') for value in names)),
                'CR ZIP 파일이 기존 디렉터리와 충돌한다')
        names.add(normal)
        if not entry.is_dir():
            files.add(normal)
        require(entry.file_size >= 0, 'CR ZIP의 원문 길이가 다르다')
    size = sum(entry.file_size for entry in entries)
    require(size <= byte_limit and len(entries) <= MAX_ARCHIVE_MEMBERS, 'CR ZIP의 유한한 입력 상한을 넘었다')
    if budget is not None:
        budget['bytes'] += size
        budget['members'] += len(entries)
        require(budget['bytes'] <= MAX_EXPANDED_BYTES and budget['members'] <= MAX_ARCHIVE_MEMBERS,
                '선택 CR 전체의 압축 해제 상한을 넘었다')
    return entries


def check_archive(path: Path, *, budget=None, depth=0) -> None:
    require(depth < MAX_ARCHIVE_DEPTH, 'CR ZIP의 중첩 깊이 상한을 넘었다')
    budget = budget if budget is not None else {'bytes': 0, 'members': 0}
    with zipfile.ZipFile(path) as archive:
        entries = _zip_members(archive, byte_limit=MAX_EXPANDED_BYTES, budget=budget)
        for entry in entries:
            if entry.is_dir():
                continue
            suffix = Path(entry.filename).suffix.lower()
            require(suffix not in ('.rar', '.7z'), '선택 CR 팩은 검증 가능한 ZIP 중첩을 사용한다')
            if suffix == '.zip':
                require(entry.file_size <= MAX_SOURCE_BYTES, 'CR 안쪽 ZIP의 입력 상한을 넘었다')
                with archive.open(entry) as member:
                    data = member.read(MAX_SOURCE_BYTES + 1)
                require(len(data) == entry.file_size, 'CR 안쪽 ZIP의 길이가 다르다')
                check_archive(io.BytesIO(data), budget=budget, depth=depth + 1)
            else:
                with archive.open(entry) as member:
                    while member.read(1 << 20):
                        pass  # CRC is checked while consuming the actual bytes.


@contextmanager
def limited_download(downloader, remaining: int):
    """Keep the existing verified HTTPS downloader and bound its actual stream."""
    original_validate = downloader.validate_archive
    def validate(path, filename):
        check_archive(path)
        return original_validate(path, filename)
    class Response:
        def __init__(self, response):
            self.response = response
        def __getattr__(self, name):
            return getattr(self.response, name)
        def __enter__(self):
            self.response.__enter__()
            try:
                length = self.response.headers.get('Content-Length')
                require(length is None or 0 < int(length) <= remaining, '선택 CR 원문의 HTTP 길이 상한을 넘었다')
                return self
            except BaseException:
                self.response.__exit__(*sys.exc_info())
                raise
        def __exit__(self, *args):
            return self.response.__exit__(*args)
        def iter_content(self, **kwargs):
            size = 0
            for block in self.response.iter_content(**kwargs):
                size += len(block)
                require(size <= remaining, '선택 CR 원문의 실제 다운로드 상한을 넘었다')
                yield block
    def getter(url, **kwargs):
        return Response(downloader.requests.get(url, **kwargs))
    downloader.validate_archive = validate
    try:
        yield getter
    finally:
        downloader.validate_archive = original_validate


def download(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    jobs = verified_urls(root, scope, wg)
    location = paths(root, scope, wg)
    if (location['work'] / 'source-manifest.json').exists():
        proof = source_manifest(root, scope, wg)
        return {'packs': len(jobs), 'bytes': sum(row['bytes'] for row in proof['downloads']), 'reused': True}
    require(not all_files(root, location['derived']), 'CR 공식 원문 수집 전에 기존 변환본이 있다')
    allowed = {job['path'] for job in jobs}
    require(set(_inventory(root, location['source'])) <= allowed, 'CR 원문 영역에 선택 밖 파일이 있다')
    downloader = load_module(Path('scripts/common/bootstrap/download_meetings.py'), 'bounded_cr_verified_downloader')
    records, total = [], 0
    for job in jobs:
        relative_file(root, location['work'] / 'downloads')
        with limited_download(downloader, MAX_SOURCE_BYTES - total) as getter:
            record = downloader.download_one(root, location['source'], job, None,
                                             location['work'] / 'downloads', getter=getter)
        total += record['bytes']
        require(total <= MAX_SOURCE_BYTES, '선택 CR 원문 전체의 상한을 넘었다')
        records.append(record)
    _manifest(root, scope, wg, 'source-manifest.json', [root / job['path'] for job in jobs], downloads=records)
    source_manifest(root, scope, wg)
    return {'packs': len(jobs), 'bytes': total, 'validation': 'official_HTTPS_exact_URL_length_SHA256_ZIP_CRC'}


def source_manifest(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    jobs = verified_urls(root, scope, wg)
    proof = _read_manifest(root, scope, wg, 'source-manifest.json')
    require(proof['files'] == _inventory(root, paths(root, scope, wg)['source'])
            and set(proof['files']) == {row['path'] for row in jobs}
            and isinstance(proof.get('downloads'), list) and len(proof['downloads']) == len(jobs),
            'CR 원문 manifest의 전체 상대경로 집합이 다르다')
    total = 0
    for job, record in zip(jobs, proof['downloads']):
        require(all(record.get(key) == value for key, value in job.items())
                and record.get('final_url') == job['url'] and record.get('validation') == 'zip-crc'
                and record.get('sha256') == proof['files'][job['path']]
                and record.get('bytes') == (root / job['path']).stat().st_size,
                'CR 공식 HTTP 원문·팩 신원·SHA 검증 기록이 다르다')
        total += record['bytes']
    require(0 < total <= MAX_SOURCE_BYTES, '선택 CR 원문의 총 길이가 상한과 다르다')
    return proof


def native(wg: str, phase: int, name: str):
    return load_module(Path(f'scripts/tsg/RAN/formal/{wg}/phase-{phase}') / name,
                       f'bounded_cr_{wg}_{phase}_{Path(name).stem}')


@contextmanager
def native_context(root: Path, scope: dict, wg: str, *modules, parsed: Path | None = None):
    """Bind native readers to this workspace and the exact selected pack slots.

    Full corpus discovery includes foreign slots and meeting decisions. The
    bounded input view keeps only this WG's explicitly selected pack directories;
    the parser/chunker algorithms, attachment policy and native order stay intact.
    """
    preflight(root, scope, wg)
    import cr_other_wg
    import cr_inputs
    import tsg_cr_decision
    location = paths(root, scope, wg)
    selected_dirs = tuple(pack_directory(location['derived'], row) for row in selected_packs(scope, wg))
    saved = []
    def bind(obj, name, value):
        if hasattr(obj, name):
            saved.append((obj, name, getattr(obj, name)))
            setattr(obj, name, value)
    empty = location['work'] / '_unselected_meeting_decisions'
    require(not empty.exists(), '선택하지 않은 회의 판정 입력이 있다')
    original_slot = cr_other_wg._slot
    original_slot.cache_clear()
    @functools.lru_cache(maxsize=None)
    def selected_slot(selected):
        return original_slot(selected) if selected == wg else ((), ())
    bind(cr_other_wg, '_slot', selected_slot)
    bind(cr_inputs.axis, 'PROJECT_ROOT', root)
    bind(cr_other_wg, '_ROOT', root)
    bind(tsg_cr_decision, '_ROOT', root)
    bind(tsg_cr_decision, 'REPORTS', empty)
    original_collect = cr_other_wg.collect
    def collect(selected):
        require(selected == wg, '다른 WG의 CR 원문 탐색을 거절한다')
        files, unconverted, other = original_collect(selected)
        allowed = lambda path: any(path.is_relative_to(directory) for directory in selected_dirs)
        return ([(path, release) for path, release in files if allowed(path)],
                [path for path in unconverted if allowed(path)],
                {name: owner for name, owner in other.items() if allowed(root / name)})
    bind(cr_other_wg, 'collect', collect)
    for module in modules:
        bind(module, 'PROJECT_ROOT', root)
        bind(module, 'INPUT_DIR', location['derived'])
        bind(module, 'OUTPUT_DIR', parsed or location['parsed'])
        bind(module, 'PARSED_DIR', parsed or location['parsed'])
        bind(module, 'PHASE4_DIR', parsed or location['parsed'])
        bind(module, 'PHASE4_META', (parsed or location['parsed']) / 'cr_documents.json')
        bind(module, '_SPEC_UNIVERSE', None)
        bind(module, '_identity', None)
    cr_other_wg._slot.cache_clear()
    tsg_cr_decision._lists.cache_clear()
    try:
        yield
    finally:
        cr_other_wg._slot.cache_clear()
        tsg_cr_decision._lists.cache_clear()
        for obj, name, value in reversed(saved):
            setattr(obj, name, value)
        original_slot.cache_clear()


def transform(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    proof = source_manifest(root, scope, wg)
    location = paths(root, scope, wg)
    if (location['work'] / 'body-manifest.json').exists():
        body_manifest(root, scope, wg)
        return {'files': len(_inventory(root, location['derived'])), 'reused': True}
    # A verified pending publication is recoverable after rename/manifest interruption.
    pending = location['work'] / 'body-pending.json'
    if location['derived'].exists() and all_files(root, location['derived']):
        require(pending.is_file(), '검증 기록 없는 기존 CR 변환본을 덮어쓰지 않는다')
        document = json.loads(pending.read_text())
        require(document.get('scope_digest') == bs.selection_digest(scope)
                and document.get('source_files') == proof['files']
                and document.get('files') == _inventory(root, location['derived']),
                'CR 승격 대기 변환본의 신원·전체 상대경로 SHA가 다르다')
        save_json(root, location['work'] / 'body-manifest.json', document)
        body_manifest(root, scope, wg)
        return {'files': len(document['files']), 'recovered': True}
    location['work'].mkdir(parents=True, exist_ok=True)
    extractor = native('RAN1', 0, 'change-requests/06_extract_change_requests.py')
    converter = native('RAN1', 0, 'transform/01_transform_doc_to_docx.py')
    budget, failures = {'bytes': 0, 'members': 0}, []
    with tempfile.TemporaryDirectory(prefix='.cr-transform-', dir=location['work']) as temporary:
        stage_root = Path(temporary)
        stage = paths(stage_root, scope, wg)
        for row, job in zip(selected_packs(scope, wg), verified_urls(root, scope, wg)):
            original = root / job['path']
            check_archive(original, budget=budget)
            copied = stage_root / job['path']
            copied.parent.mkdir(parents=True, exist_ok=True)
            copy_file_atomic(original, copied)
            target = pack_directory(stage['derived'], row)
            result = extractor.extract_zip_recursive(copied, max_depth=MAX_ARCHIVE_DEPTH, dest=target)
            require(result and all(status == 'success' for status, _ in result), 'CR 원래 압축 해제기의 팩·중첩 ZIP 처리가 실패했다')
        for path in sorted(stage['derived'].rglob('*')):
            if not path.is_file() or not converter.needs_conversion(path):
                continue
            target = converter.conversion_target(path)
            result = converter.process_file((path, target, 'docx' if converter.is_ooxml(path) else 'doc'))
            if not result.get('success'):
                failures.append(path.relative_to(stage_root).as_posix())
        docx_expanded = 0
        for path in sorted(stage['derived'].rglob('*')):
            if not path.is_file() or path.suffix.lower() != '.docx':
                continue
            if not zipfile.is_zipfile(path):
                continue  # native unconverted-input checks determine whether it is required.
            with zipfile.ZipFile(path) as archive:
                entries = _zip_members(archive, byte_limit=MAX_DOCX_BYTES)
                docx_expanded += sum(entry.file_size for entry in entries)
                require(docx_expanded <= MAX_EXPANDED_BYTES, '선택 CR DOCX XML의 전체 해제 상한을 넘었다')
                import zip_names
                require(zip_names.testzip(archive) is None, 'CR DOCX 원문 또는 변환본 CRC가 다르다')
        files = {relative_file(root, location['derived'] / path.relative_to(stage['derived'])): file_hash(path)
                 for path in all_files(stage_root, stage['derived'])}
        require(files, '선택 CR 팩의 압축 해제 본문이 없다')
        document = {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg, 'kind': 'CR',
                    'packs': selected_packs(scope, wg), 'files': files, 'source_files': proof['files'],
                    'conversion_failures': sorted(failures)}
        save_json(root, pending, document)
        location['derived'].parent.mkdir(parents=True, exist_ok=True)
        if location['derived'].exists():
            require(not any(location['derived'].iterdir()), 'CR 변환 영역에 승격 중 다른 파일이 생겼다')
            location['derived'].rmdir()
        os.replace(stage['derived'], location['derived'])
        save_json(root, location['work'] / 'body-manifest.json', document)
    body_manifest(root, scope, wg)
    return {'files': len(files), 'conversion_failures': len(failures), 'native_conversion': 'sequential'}


def body_manifest(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    source = source_manifest(root, scope, wg)
    proof = _read_manifest(root, scope, wg, 'body-manifest.json')
    require(proof.get('source_files') == source['files']
            and proof['files'] == _inventory(root, paths(root, scope, wg)['derived']),
            'CR 원문과 변환본의 전체 상대경로·SHA 집합이 다르다')
    allowed = [pack_directory(paths(root, scope, wg)['derived'], row) for row in selected_packs(scope, wg)]
    require(all(any((root / name).is_relative_to(directory) for directory in allowed) for name in proof['files']),
            'CR 변환 manifest에 선택 밖 팩·Release 파일이 있다')
    return proof


def _parser(wg: str):
    return native(wg, 4, 'cr-parser/' + ('01' if wg == 'RAN5' else '02') + '_parse_cr_documents.py')


def _records(document: dict, wg: str) -> list[dict]:
    return document['cr_documents' if wg == 'RAN1' else 'documents']


def native_source_release(parser, path: Path) -> str | None:
    """Keep native filename/form precedence while requiring source-owned evidence."""
    release = parser.extract_release_from_filename(path.name)
    if release:
        return release
    document = parser.docx_text.open_document(str(path))
    form = parser.find_cr_form_table(document)
    return parser.extract_release_from_cr_form(form) if form is not None else None


def read_native_metadata(root: Path, scope: dict, wg: str) -> dict[str, dict]:
    """Run the native sequential cover/form normalization before scope intersection."""
    body = body_manifest(root, scope, wg)
    parser = _parser(wg)
    cover_parser = native(wg, 4, 'cr-parser/01_parse_cover_sheets.py') if wg != 'RAN5' else None
    location = paths(root, scope, wg)
    location['work'].mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.cr-native-metadata-', dir=location['work']) as temporary:
        view = Path(temporary)
        with native_context(root, scope, wg, *([parser, cover_parser] if cover_parser else [parser]), parsed=view):
            import cr_attachments
            import cr_other_wg
            import tsg_cr_decision
            covers = []
            if cover_parser:
                for path, release in cover_parser.collect_cover_sheets():
                    require(relative_file(root, path) in body['files'], 'CR 표지가 검증 원문 집합 밖에 있다')
                    cover = cover_parser.parse_cover_sheet(path, release)
                    # A pack cover can list only other WGs; the native form
                    # parser still independently identifies this WG's documents.
                    require(not cover.cr_entries or not cover.errors, '선택 CR 팩 표지의 native 파싱 오류가 있다')
                    covers.append(asdict(cover))
                save_json(root, view / 'cover_sheets.json', {'crpacks': covers})
            candidates = parser.collect_cr_documents()
            _, unconverted, other_wg = cr_other_wg.collect(wg)
            for path in unconverted:
                release = parser.extract_release_from_filename(path.name)
                folder_release = cr_other_wg.release(path)
                require(release is not None and release != folder_release,
                        '선택 CR 후보의 변환본을 읽을 수 없다')
            results = []
            for path, release in candidates:
                require(relative_file(root, path) in body['files'], 'CR 파서 입력이 검증 원문 집합 밖에 있다')
                results.append(parser.parse_cr_document(path, release))
            results, attachments = cr_attachments.split(results, parser._TDOC_RE, parser._norm_tdoc)
            results, tsg_direct = tsg_cr_decision.split_tsg_cr(results)
            cover_fixes = tsg_cr_decision.reconcile_cover_numbers(results, parser.cover_number)
            results, no_form = cr_attachments.split_no_form(results)
            results.sort(key=lambda row: row.source_path)
            # Select only a source-owned identity whose native target Release
            # equals the requested release of the exact containing pack slot.
            selected, excluded, hits = [], [], Counter()
            packs = selected_packs(scope, wg)
            for record in results:
                path = root / record.source_path
                row = next((item for item in packs if path.is_relative_to(pack_directory(location['derived'], item))), None)
                require(row is not None, 'CR native 기록이 선택 팩 밖의 원문을 가리킨다')
                require(record.tdoc_number and parser._TDOC_RE.fullmatch(record.tdoc_number),
                        '선택 팩 CR의 native WG 신원을 읽지 못했다')
                require(re.fullmatch(r'Rel-\d{1,2}', record.release or '') is not None
                        and native_source_release(parser, path) == record.release,
                        'CR 파일명·native 서식에서 target Release 근거를 읽지 못했다')
                if record.release != row['release']:
                    excluded.append({'path': record.source_path, 'reason': 'native_target_Release_outside_selection',
                                     'tdoc_number': record.tdoc_number, 'native_release': record.release})
                    continue
                require(not record.errors and isinstance(record.spec_number, str)
                        and re.fullmatch(r'\d{2}\.\d{3}(?:-\d+)?', record.spec_number)
                        and record.cr_pack_id == row['pack_id'], '선택 CR의 native 서식·규격·팩 파싱이 실패했다')
                selected.append(record)
                hits[(row['pack_id'], row['release'])] += 1
            require(all(hits[(row['pack_id'], row['release'])] for row in packs),
                    '선택한 각 공식 팩에 해당 WG·실제 target Release의 CR이 있어야 한다')
            identities = {}
            for record in selected:
                key = (record.spec_number, record.release, record.cr_number, record.rev)
                require(record.tdoc_number not in identities or identities[record.tdoc_number] == key,
                        '같은 CR 제출번호에 서로 다른 규격·Release·CR 판본이 섞였다')
                identities[record.tdoc_number] = key
            if wg == 'RAN3':
                unique = parser.deduplicate_by_tdoc(selected, parser.cover_listed(view / 'cover_sheets.json'))
            elif wg == 'RAN5':
                unique = parser.deduplicate_by_tdoc(selected, parser.cover_listed(selected))
            else:
                unique = parser.deduplicate_by_tdoc(selected)
            fixes, unlisted, kept_spec = tsg_cr_decision.correct_identity(unique)
            if wg == 'RAN5':
                parser.correct_revision(unique, fixes)
            require(unique and not fixes and not cover_fixes,
                    'CR 팩 단독 입력에 선택하지 않은 회의 신원 보정이 섞였다')
            selected_ids = {row.tdoc_number for row in unique}
            selected_covers = [{**cover, 'cr_entries': [row for row in cover['cr_entries']
                                if row.get('tdoc_number') in selected_ids]}
                               for cover in covers]
            metadata = {'profile': PROFILE, 'scope_digest': bs.selection_digest(scope),
                        'unique_crs': len(unique), 'total_cr_docs_found': len(candidates),
                        'unconverted_doc': [relative_file(root, path) for path in unconverted],
                        cr_attachments.METADATA_KEY: dict(sorted(attachments.items())),
                        cr_attachments.NO_FORM_KEY: no_form, 'other_wg_cr': other_wg,
                        'tsg_direct_cr': [asdict(row) for row in tsg_direct],
                        'duplicate_paths': (parser.duplicate_paths(selected, unique) if hasattr(parser, 'duplicate_paths')
                                            else {row.source_path: row.tdoc_number for row in selected if row not in unique}),
                        'selection_excluded': sorted(excluded, key=lambda row: row['path']),
                        'registry_identity_corrections': fixes, 'registry_identity_unlisted': unlisted,
                        'registry_identity_kept_spec': kept_spec,
                        'meeting_decision_inputs': 'outside_CR_pack_selection', 'errors_count': 0}
            documents = {'cr_documents' if wg == 'RAN1' else 'documents': [parser.cr_record(row) for row in unique],
                         'metadata': metadata}
            output = {'cr_documents.json': documents}
            if wg == 'RAN5':
                packs5, stats = parser.build_crpacks(unique)
                output['crpacks.json'] = {'packs': packs5, 'metadata': stats}
            else:
                output['cover_sheets.json'] = {'crpacks': selected_covers, 'metadata': {'profile': PROFILE}}
            output['selected_cr_documents.json'] = {'schema': 1, 'wg': wg, 'kind': 'CR',
                'scope_digest': bs.selection_digest(scope), 'profile': PROFILE, 'packs': packs,
                'selected_tdocs': sorted(selected_ids), 'selection_excluded': metadata['selection_excluded'],
                'source_files': body['files']}
            return output


def parse(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    location = paths(root, scope, wg)
    output = read_native_metadata(root, scope, wg)
    require({path.relative_to(location['parsed']).as_posix() for path in all_files(root, location['parsed'])} <= set(output),
            'CR 파싱 영역에 선택 밖 산출물이 있다')
    for name in output:
        relative_file(root, location['parsed'] / name)
    publish_json_set([(location['parsed'] / name, document) for name, document in output.items()])
    _manifest(root, scope, wg, 'parsed-manifest.json', all_files(root, location['parsed']),
              source_files=body_manifest(root, scope, wg)['files'], profile=PROFILE)
    records = parsed_documents(root, scope, wg)
    return {'documents': len(records), 'profile': PROFILE,
            'selection_excluded': len(output['selected_cr_documents.json']['selection_excluded']),
            'parser': f'{wg}/phase-4:native_cover_form_attachment_identity_and_deduplication'}


def parsed_documents(root: Path, scope: dict, wg: str | None = None) -> list[dict]:
    wg = selected_wg(scope, wg)
    body = body_manifest(root, scope, wg)
    location = paths(root, scope, wg)
    proof = _read_manifest(root, scope, wg, 'parsed-manifest.json')
    names = {'cr_documents.json', 'selected_cr_documents.json', 'crpacks.json' if wg == 'RAN5' else 'cover_sheets.json'}
    require(proof.get('source_files') == body['files'] and proof.get('profile') == PROFILE
            and proof['files'] == _inventory(root, location['parsed'])
            and {path.relative_to(location['parsed']).as_posix() for path in all_files(root, location['parsed'])} == names,
            'CR 파싱 전체 상대경로·SHA·원문 범위가 다르다')
    selection = json.loads((location['parsed'] / 'selected_cr_documents.json').read_text())
    require(selection.get('scope_digest') == bs.selection_digest(scope) and selection.get('profile') == PROFILE
            and selection.get('wg') == wg and selection.get('kind') == 'CR'
            and selection.get('packs') == selected_packs(scope, wg) and selection.get('source_files') == body['files'],
            'CR 파싱의 고정한 신원·원문 집합이 다르다')
    document = json.loads((location['parsed'] / 'cr_documents.json').read_text())
    records = _records(document, wg)
    require(isinstance(records, list) and records and document['metadata'].get('profile') == PROFILE
            and not document['metadata'].get('errors_count')
            and Counter(row.get('tdoc_number') for row in records) == Counter(selection.get('selected_tdocs', [])),
            'CR native 파싱의 선택 제출번호·완료 집합이 다르다')
    seen = set()
    for row in records:
        path = root / row['source_path']
        pack = next((item for item in selected_packs(scope, wg)
                     if path.is_relative_to(pack_directory(location['derived'], item))), None)
        require(pack is not None and row.get('cr_pack_id') == pack['pack_id']
                and row.get('release') == pack['release'] and row['source_path'] in body['files']
                and re.fullmatch(r'R' + wg[-1] + r'-\d{6,7}', row.get('tdoc_number', ''))
                and row['tdoc_number'] not in seen and not row.get('errors'),
                'CR 원래 파싱의 WG·실제 Release·팩·원문 신원이 다르다')
        seen.add(row['tdoc_number'])
    return records


def _uri(kind: str, value: str) -> str:
    if kind == 'cr':
        return 'tdoc:' + value
    return 'tdoc:' + {'pack': 'crpack/', 'spec': 'spec/', 'release': 'release/'}[kind] + (
        value.replace('.', '_') if kind == 'spec' else value.replace('-', '_') if kind == 'release' else value)


def projected_documents(root: Path, scope: dict, wg: str) -> dict[str, dict]:
    records = parsed_documents(root, scope, wg)
    ids = {row['tdoc_number'] for row in records}
    location = paths(root, scope, wg)
    if wg == 'RAN5':
        raw_packs = json.loads((location['parsed'] / 'crpacks.json').read_text())['packs']
        packs = [{'@id': _uri('pack', row['crPackId']), '@type': 'CRPack', 'tdoc:crPackId': row['crPackId'],
                  **({'tdoc:tsgMeeting': row['tsgMeeting']} if row.get('tsgMeeting') else {}),
                  'hasCR': [_uri('cr', number) for number in row['tdocNumbers']]} for row in raw_packs]
        crs = []
        for row in records:
            node = {'@id': _uri('cr', row['tdoc_number']), '@type': 'CR',
                    'belongsToCRPack': _uri('pack', row['cr_pack_id'])}
            for raw, prop in (('reason_for_change', 'reasonForChange'), ('summary_of_change', 'summaryOfChange'),
                              ('consequences_if_not_approved', 'consequencesIfNotApproved')):
                if row.get(raw):
                    node['tdoc:' + prop] = row[raw]
            for raw, prop in (('affects_core_spec', 'affectsCoreSpec'), ('affects_test_spec', 'affectsTestSpec'),
                              ('affects_om_spec', 'affectsOMSpec')):
                if row.get(raw):
                    node[prop] = [_uri('spec', number) for number in row[raw]]
            crs.append(node)
    else:
        generator = native(wg, 4, 'cr-parser/03_generate_cr_jsonld.py')
        with native_context(root, scope, wg, generator):
            cover = json.loads((location['parsed'] / 'cover_sheets.json').read_text())
            # Only actual selected body records can own a CR in this profile.
            cover['crpacks'] = [{**row, 'cr_entries': [entry for entry in row['cr_entries']
                                if entry.get('tdoc_number') in ids]} for row in cover['crpacks']]
            documents = {'cr_documents' if wg == 'RAN1' else 'documents': records}
            packs = generator.generate_crpacks(cover, documents, ids)
            crs, _ = generator.generate_cr_extensions(documents, ids, set(), generator.SectionIndex([]))
    by_id = {_uri('cr', row['tdoc_number']): row for row in records}
    require(Counter(node['@id'] for node in crs) == Counter(by_id.keys()), 'CR native JSON-LD의 제출번호 집합이 다르다')
    for node in crs:
        row = by_id[node['@id']]
        node['tdoc:tdocNumber'] = row['tdoc_number']
        node['modifies'] = _uri('spec', row['spec_number'])
        node['targetRelease'] = _uri('release', row['release'])
        for raw, prop in (('cr_number', 'crNumber'), ('rev', 'crRevision'), ('category', 'crCategory'),
                          ('title', 'title'), ('clauses_affected', 'clausesAffected')):
            if row.get(raw):
                node['tdoc:' + prop] = str(row[raw])
    specs = sorted({row['spec_number'] for row in records} | {spec for row in records
                   for key in ('affects_core_spec', 'affects_test_spec', 'affects_om_spec') for spec in row.get(key, [])})
    hubs = [{'@id': _uri('spec', spec), '@type': 'Spec', 'tdoc:specNumber': spec} for spec in specs]
    hubs += [{'@id': _uri('release', release), '@type': 'Release', 'tdoc:releaseName': release}
             for release in sorted({row['release'] for row in records})]
    from ontology.jsonld_context import canonical_document
    return {name: canonical_document({'@graph': nodes}, wg=wg) for name, nodes in
            (('crpacks.jsonld', packs), ('cr_extensions.jsonld', crs),
             ('section_extensions.jsonld', []), ('spec_dynamic.jsonld', hubs))}


def jsonld(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    documents = projected_documents(root, scope, wg)
    directory = paths(root, scope, wg)['instances']
    require({path.relative_to(directory).as_posix() for path in all_files(root, directory)} <= set(documents),
            '선택 CR JSON-LD 영역에 범위 밖 파일이 있다')
    for name in documents:
        relative_file(root, directory / name)
    publish_json_set([(directory / name, document) for name, document in documents.items()])
    _manifest(root, scope, wg, 'metadata-manifest.json', all_files(root, directory), profile=PROFILE,
              parsed_files=_read_manifest(root, scope, wg, 'parsed-manifest.json')['files'])
    instance_documents(root, scope, wg)
    return {'profile': PROFILE, 'documents': list(documents), 'nodes': sum(len(doc['@graph']) for doc in documents.values())}


def instance_documents(root: Path, scope: dict, wg: str) -> list[dict]:
    expected = projected_documents(root, scope, wg)
    directory = paths(root, scope, wg)['instances']
    proof = _read_manifest(root, scope, wg, 'metadata-manifest.json')
    require(proof.get('profile') == PROFILE and proof['files'] == _inventory(root, directory)
            and proof.get('parsed_files') == _read_manifest(root, scope, wg, 'parsed-manifest.json')['files']
            and {path.relative_to(directory).as_posix() for path in all_files(root, directory)} == set(expected),
            '선택 CR JSON-LD manifest의 전체 파일 집합이 다르다')
    for name, document in expected.items():
        require(json.loads((directory / name).read_text()) == document,
                'CR JSON-LD의 native 서식·팩·실제 Release 값이 다르다')
    return list(expected.values())


def shacl(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    return sources.shacl_documents(root, instance_documents(root, scope, wg), PROFILE)


def provision(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    require_default_write_targets(root, wg)
    instance_documents(root, scope, wg)
    return sources.provision(root, scope, wg, phase=4)


def graph_values(records: list[dict]) -> list[dict]:
    fields = (('tdoc_number', 'tdocNumber'), ('cr_pack_id', 'crPackId'), ('release', 'release'),
              ('spec_number', 'specNumber'), ('cr_number', 'crNumber'), ('rev', 'crRevision'),
              ('title', 'title'), ('category', 'crCategory'), ('work_item', 'workItem'), ('source', 'source'),
              ('clauses_affected', 'clausesAffected'), ('reason_for_change', 'reasonForChange'),
              ('summary_of_change', 'summaryOfChange'), ('consequences_if_not_approved', 'consequencesIfNotApproved'))
    return [{prop: row.get(raw) or None for raw, prop in fields} for row in records]


def load(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    require_default_write_targets(root, wg)
    instance_documents(root, scope, wg)
    records = parsed_documents(root, scope, wg)
    projected = projected_documents(root, scope, wg)
    graphs = {name: document['@graph'] for name, document in projected.items()}
    loader = native(wg, 4, 'neo4j/01_load_cr_ontology.py')
    from common import credentials
    from neo4j import GraphDatabase
    with GraphDatabase.driver(neo4j_uri(wg), auth=credentials.neo4j_auth()) as driver:
        with driver.session() as session:
            loader.create_indexes(session)
            with session.begin_transaction() as tx:
                if wg == 'RAN5':
                    packs = json.loads((paths(root, scope, wg)['parsed'] / 'crpacks.json').read_text())['packs']
                    loader.load_crpacks(tx, packs)
                    count = loader.load_cr_extensions(tx, records)
                    links = loader.load_crpack_relationships(tx, packs)
                    loader.load_cross_spec(tx, records)
                else:
                    loader.load_crpack_nodes(tx, graphs['crpacks.jsonld'])
                    loader.load_dynamic_specs(tx, [row for row in graphs['spec_dynamic.jsonld']
                                                   if row.get('@type') in ('Spec', 'tdoc:Spec')])
                    count = loader.load_cr_extensions(tx, graphs['cr_extensions.jsonld'])
                    links = loader.load_crpack_relationships(tx, graphs['cr_extensions.jsonld'], graphs['crpacks.jsonld'])
                    loader.load_affects_spec(tx, graphs['cr_extensions.jsonld'])
                require(count == len(records) and links == len(records), 'CR native 적재의 문서·팩 양방향 연결 수가 다르다')
                # These properties and two schema relations come directly from
                # each retained native CR form. There is no decision/WI inference.
                result = tx.run('UNWIND $rows AS d MATCH (cr:CR {tdocNumber:d.tdocNumber}) '
                    'SET cr += d SET cr.scopeDigest=$digest, cr.validationProfile=$profile '
                    'MERGE (sp:Spec {id:d.specId}) SET sp.specNumber=d.specNumber '
                    'MERGE (r:Release {releaseName:d.release}) SET r.id=d.releaseId '
                    'MERGE (cr)-[:MODIFIES]->(sp) MERGE (cr)-[:TARGET_RELEASE]->(r) '
                    'RETURN count(cr) AS n', rows=[{**row, 'specId': _uri('spec', row['specNumber']),
                    'releaseId': _uri('release', row['release'])} for row in graph_values(records)],
                    digest=bs.selection_digest(scope), profile=PROFILE).single()
                require(result and result['n'] == len(records), 'CR native 신원·규격·Release 연결이 빠졌다')
                tx.commit()
    return {'documents': len(records), 'profile': PROFILE, 'native_loader': f'{wg}/phase-4',
            'TS_section_reconciliation': 'full_build_workflow', 'meeting_decisions': 'separate_material_workflow'}


WG5_CHUNK_FIELDS = {'chunk_id': 'chunkId', 'tdoc_number': 'tdocNumber', 'chunk_type': 'chunkType',
    'section_title': 'sectionTitle', 'content': 'text', 'token_count': 'tokenCount', 'strategy': 'strategy',
    'spec_number': 'specNumber', 'release': 'release', 'category': 'category', 'clauses_affected': 'clausesAffected',
    'has_tables': 'hasTables', 'has_figures': 'hasFigures', 'cr_number': 'crNumber', 'cr_pack_id': 'crPackId',
    'meeting': 'meeting', 'tsg_meeting': 'tsgMeeting', 'source': 'source', 'title': 'title', 'work_item': 'workItem',
    'section_ids': 'sectionIds', 'chunk_section_id': 'chunkSectionId', 'chunk_index': 'chunkIndex',
    'total_chunks': 'totalChunks', 'body_snippet': 'bodySnippet', '_crDelProof': '_crDelProof'}
PROVENANCE_FIELDS = ('release', 'specReleases', 'sourceFiles', 'scopeDigest', 'sourceArchiveSha256')


def native_chunk_dict(chunk, wg: str) -> dict:
    # RAN5's native CLI explicitly publishes these names (its internal dataclass
    # uses snake_case); the other four WGs already serialize their native names.
    return ({public: getattr(chunk, raw) for raw, public in WG5_CHUNK_FIELDS.items()}
            if wg == 'RAN5' else asdict(chunk))


def _wg5_metadata(root: Path, scope: dict, wg: str, records: list[dict]) -> dict:
    metadata = {row['tdoc_number']: {'cr_number': row.get('cr_number', ''), 'rev': row.get('rev', ''),
                'cr_pack_id': row.get('cr_pack_id', ''), 'meeting': '', 'tsg_meeting': '', 'source': '',
                'title': row.get('title') or '', 'work_item': row.get('work_item') or ''} for row in records}
    for pack in json.loads((paths(root, scope, wg)['parsed'] / 'crpacks.json').read_text())['packs']:
        for tdoc in pack['tdocNumbers']:
            if tdoc in metadata:
                metadata[tdoc]['tsg_meeting'] = pack.get('tsgMeeting', '')
                if not metadata[tdoc]['cr_pack_id']:
                    metadata[tdoc]['cr_pack_id'] = pack['crPackId']
    return metadata


@contextmanager
def native_chunk_population(root: Path, scope: dict, wg: str):
    """Resolve the original native body/continuation choice without tokenization."""
    records = parsed_documents(root, scope, wg)
    by_id = {row['tdoc_number']: row for row in records}
    proof = body_manifest(root, scope, wg)
    parser = native(wg, 8, 'cr-parser/01_parse_cr_chunks.py')
    document = json.loads((paths(root, scope, wg)['parsed'] / 'cr_documents.json').read_text())
    excluded = {row['path'] for row in document['metadata']['selection_excluded']}
    with native_context(root, scope, wg, parser):
        import cr_other_wg
        import cr_inputs
        import cr_attachments
        import cr_identity
        original_collect = cr_other_wg.collect
        def collect(selected):
            files, unconverted, other = original_collect(selected)
            return ([(path, release) for path, release in files if relative_file(root, path) not in excluded],
                    [path for path in unconverted if relative_file(root, path) not in excluded], other)
        cr_other_wg.collect = collect
        try:
            if wg == 'RAN5':
                identity = cr_identity.CRIdentity(wg, paths(root, scope, wg)['parsed'],
                                                 paths(root, scope, wg)['derived'], parser._name_tdoc)
                files, unconverted, _ = collect(wg)
                denied = set(cr_attachments.recorded_attachments(parser.PHASE4_META)) | set(cr_attachments.recorded_no_form(parser.PHASE4_META))
                unconverted = cr_inputs.selected_unconverted(files, unconverted, project_root=root, excluded_paths=denied)
                require(not unconverted, '선택 CR 본문 후보의 변환본이 없다')
                candidates = sorted((path for path, _ in cr_inputs.without_covers(files)
                                     if relative_file(root, path) not in denied), key=lambda path: (not identity.recorded(path), str(path)))
                cover_map, record_map, continuations = {}, _wg5_metadata(root, scope, wg, records), {}
            else:
                cover_map, record_map = parser.load_phase4_metadata()
                if wg == 'RAN4':
                    candidates, continuations = parser.collect_cr_files(cover_map, record_map)
                else:
                    candidates, continuations = parser.collect_cr_files(), {}
                identity = parser.identity()
            entries, seen = [], set()
            for path in candidates:
                resolved = identity.record(path) if wg == 'RAN5' else identity.resolve(path)
                tdoc = resolved['tdoc_number'] if wg == 'RAN5' and resolved else resolved[2] if resolved else None
                require(tdoc in by_id, 'CR native 청킹 후보가 선택 제출번호·Release 밖에 있다')
                if tdoc in seen:
                    continue  # Native recorded-file-first duplicate policy.
                extra = tuple(continuations.get(tdoc, ()))
                names = [relative_file(root, item) for item in (path, *extra)]
                row = by_id[tdoc]
                selected = next(pack for pack in selected_packs(scope, wg)
                                if pack['pack_id'] == row['cr_pack_id'] and pack['release'] == row['release'])
                directory = pack_directory(paths(root, scope, wg)['derived'], selected)
                require(len(set(names)) == len(names) and all(name in proof['files'] and name not in excluded
                        and (root / name).is_relative_to(directory) for name in names),
                        'CR native 본문·첨부 선택이 검증 팩·Release·원문 집합과 다르다')
                entries.append((tdoc, path, extra, names))
                seen.add(tdoc)
            require(seen == set(by_id), '선택 CR의 native 본문 후보가 빠졌다')
            yield parser, entries, by_id, cover_map, record_map, document
        finally:
            cr_other_wg.collect = original_collect


def native_body_files(root: Path, scope: dict, wg: str) -> dict[str, list[str]]:
    with native_chunk_population(root, scope, wg) as (_, entries, *_rest):
        return {tdoc: names for tdoc, _path, _extra, names in entries}


def read_native_chunks(root: Path, scope: dict, wg: str) -> tuple[list[dict], dict, dict[str, list[str]]]:
    """Native body discovery, ordered XML readers and per-CR hardening, sequentially."""
    with native_chunk_population(root, scope, wg) as population:
        parser, entries, by_id, cover_map, record_map, document = population
        import cr_identity
        import tsg_cr_decision
        reader = parser._Reader() if wg == 'RAN5' else None
        chunks, source_files, omitted_all = [], {}, []
        try:
            for tdoc, path, extra, names in entries:
                row, omitted = by_id[tdoc], []
                if wg == 'RAN5':
                    form, proposal, error, _strict = reader.read(str(path))
                    require(form is not None and proposal is not None, 'RAN5 native CR 본문을 읽지 못했다')
                    form.tdoc_number, form.spec_number, form.release = tdoc, row['spec_number'], row['release']
                    body_text, body_sections, tables, figures = proposal
                    meta = record_map[tdoc]
                    label = tsg_cr_decision.sheet_cr_label(cr_identity.cr_label(meta), tdoc, meta.get('cr_pack_id', ''))
                    result = parser.generate_cr_chunks(form, body_text, body_sections, tables, figures,
                                                       phase4_meta=meta, cr_number=label, omitted=omitted)
                else:
                    kwargs = {'extra': extra} if wg == 'RAN4' else {}
                    result = parser.parse_single_cr(path, cover_map, record_map, omitted=omitted, **kwargs)
                require(result, '선택 CR의 native 본문 청커가 청크를 만들지 못했다')
                native_rows = parser._harden_per_cr([native_chunk_dict(chunk, wg) for chunk in result])
                require(native_rows and all(chunk.get('tdocNumber') == tdoc
                        and chunk.get('specNumber') == row['spec_number'] for chunk in native_rows),
                        'CR native 청크 신원·규격이 실제 서식과 다르다')
                # Native RAN5 already publishes the form release. Other WGs
                # acquire it as additional provenance without changing the body.
                require(all(not chunk.get('release') or chunk['release'] == row['release'] for chunk in native_rows),
                        'CR native 청크 Release가 선택 서식과 다르다')
                chunks.extend(native_rows)
                source_files[tdoc] = names
                if omitted:
                    omitted_all.append({'tdocNumber': tdoc, 'specNumber': row['spec_number'], 'sections': omitted})
            stats = {'profile': PROFILE, 'total_cr_files': len(source_files), 'total_chunks': len(chunks),
                     'header_chunks': sum(row.get('chunkType') == 'header' for row in chunks),
                     'body_chunks': sum(row.get('chunkType') != 'header' for row in chunks),
                     'strategy_distribution': dict(Counter(next(row.get('strategy', '') for row in chunks
                                if row['tdocNumber'] == tdoc) for tdoc in sorted(source_files))),
                     'errors': 0, 'unchangedSectionsOmitted': omitted_all,
                     'selection_excluded': document['metadata']['selection_excluded']}
            return chunks, stats, source_files
        finally:
            if reader is not None:
                reader.close()


def release_payload(root: Path, scope: dict, wg: str, record: dict, files: list[str]) -> dict:
    source = source_manifest(root, scope, wg)
    row = next(item for item in selected_packs(scope, wg) if item['pack_id'] == record['cr_pack_id']
               and item['release'] == record['release'])
    original = relative_file(root, pack_directory(paths(root, scope, wg)['source'], row).with_suffix('.zip'))
    return {'release': record['release'], 'specReleases': [record['release']], 'sourceFiles': files,
            'scopeDigest': bs.selection_digest(scope), 'sourceArchiveSha256': source['files'][original]}


def chunks(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    rows, stats, selected_sources = read_native_chunks(root, scope, wg)
    records = {row['tdoc_number']: row for row in parsed_documents(root, scope, wg)}
    for row in rows:
        provenance = release_payload(root, scope, wg, records[row['tdocNumber']], selected_sources[row['tdocNumber']])
        require(all(key not in row or row[key] == value for key, value in provenance.items()),
                'CR 추가 출처가 native 청크 값을 바꾼다')
        row.update(provenance)
    directory = paths(root, scope, wg)['chunks']
    names = {wg.lower() + '_cr_chunks.json', 'parse_stats.json'}
    require({path.relative_to(directory).as_posix() for path in all_files(root, directory)} <= names,
            'CR 청크 영역에 선택 밖 파일이 있다')
    document = {'metadata': stats, 'chunks': rows, 'selected_sources': selected_sources,
                'scope_digest': bs.selection_digest(scope), 'profile': PROFILE}
    for name in names:
        relative_file(root, directory / name)
    publish_json_set([(directory / (wg.lower() + '_cr_chunks.json'), document), (directory / 'parse_stats.json', stats)])
    _manifest(root, scope, wg, 'chunks-manifest.json', all_files(root, directory), profile=PROFILE,
              source_files=body_manifest(root, scope, wg)['files'],
              parsed_files=_read_manifest(root, scope, wg, 'parsed-manifest.json')['files'])
    checked = chunk_document(root, scope, wg)
    return {'documents': len(records), 'chunks': len(checked['chunks']), 'profile': PROFILE,
            'native_parser': f'{wg}/phase-8:native_body_selection_XML_reader_chunker_and_hardening'}


def chunk_document(root: Path, scope: dict, wg: str) -> dict:
    records = {row['tdoc_number']: row for row in parsed_documents(root, scope, wg)}
    proof = _read_manifest(root, scope, wg, 'chunks-manifest.json')
    directory = paths(root, scope, wg)['chunks']
    body = body_manifest(root, scope, wg)
    require(proof.get('profile') == PROFILE and proof['files'] == _inventory(root, directory)
            and proof.get('source_files') == body['files']
            and proof.get('parsed_files') == _read_manifest(root, scope, wg, 'parsed-manifest.json')['files']
            and {path.relative_to(directory).as_posix() for path in all_files(root, directory)} ==
                {wg.lower() + '_cr_chunks.json', 'parse_stats.json'}, 'CR 청크 manifest의 상대경로·원문 SHA 집합이 다르다')
    document = json.loads((directory / (wg.lower() + '_cr_chunks.json')).read_text())
    require(document.get('scope_digest') == bs.selection_digest(scope) and document.get('profile') == PROFILE
            and isinstance(document.get('chunks'), list) and document['chunks']
            and isinstance(document.get('selected_sources'), dict) and set(document['selected_sources']) == set(records)
            and document.get('metadata') == json.loads((directory / 'parse_stats.json').read_text()),
            'CR 청크 문서의 고정한 선택·통계가 다르다')
    require(document['selected_sources'] == native_body_files(root, scope, wg),
            'CR 청크의 본문 출처가 실제 native 본문·첨부 선택과 다르다')
    seen, covered = set(), set()
    for row in document['chunks']:
        identity = row.get('chunkId')
        tdoc = row.get('tdocNumber')
        require(tdoc in records and isinstance(identity, str) and identity and identity not in seen
                and isinstance(row.get('text'), str) and row['text'].strip()
                and row.get('specNumber') == records[tdoc]['spec_number'], 'CR 청크의 본문·고유 신원·규격이 다르다')
        selected_sources = document['selected_sources'][tdoc]
        require(isinstance(selected_sources, list) and selected_sources and len(set(selected_sources)) == len(selected_sources)
                and all(name in body['files'] for name in selected_sources), 'CR 청크의 실제 본문 상대경로가 다르다')
        require(all(row.get(key) == value for key, value in release_payload(root, scope, wg, records[tdoc], selected_sources).items()),
                'CR 청크의 팩·Release·원문 출처가 다르다')
        seen.add(identity)
        covered.add(tdoc)
    require(covered == set(records) and document['metadata'].get('total_chunks') == len(seen),
            '선택 CR의 본문 청크·통계가 빠졌다')
    return document


def _valid_vector(vector, dimension: int, *, stored=False) -> None:
    require(isinstance(vector, list) and len(vector) == dimension
            and all(type(value) in (int, float) and math.isfinite(value) for value in vector),
            'CR 벡터의 등록 차원·유한값 검사가 실패했다')
    norm = math.sqrt(sum(value * value for value in vector))
    require(math.isfinite(norm) and norm > 0 and (not stored or abs(norm - 1.0) <= 1e-3),
            'CR cosine 벡터의 양의 norm·저장 정규화 검사가 실패했다')


def verify_vector_inventory(client, collection: str, document: dict, point_id, *, dimension=None) -> dict:
    from common.embedding_registry import encoder_for
    dimension = encoder_for(collection).dim if dimension is None else dimension
    names = {row.name for row in client.get_collections().collections}
    require(collection in names, '선택 CR의 native 벡터 컬렉션이 없다')
    prefix = collection.removesuffix('cr_chunks')
    for name in sorted(names):
        if name.lower().startswith(prefix) and name != collection:
            require(client.count(collection_name=name, exact=True).count == 0,
                    'CR 단독 구축의 선택 WG에 다른 자료의 벡터가 있다')
    config = client.get_collection(collection).config.params.vectors
    require(not isinstance(config, dict) and config.size == dimension
            and str(getattr(config.distance, 'value', config.distance)).lower() == 'cosine',
            'CR 컬렉션의 벡터 차원·거리가 등록된 native 인코더와 다르다')
    expected = {row['chunkId']: row for row in document['chunks']}
    require(client.count(collection, exact=True).count == len(expected), '범위 CQ: 실제 CR 벡터 수가 선택 청크와 다르다')
    actual, offsets, offset = {}, set(), None
    while True:
        points, next_offset = client.scroll(collection, limit=128, offset=offset, with_payload=True, with_vectors=True)
        for point in points:
            payload = point.payload or {}
            identity = payload.get('chunkId')
            require(identity in expected and identity not in actual and point.id == point_id(identity)
                    and payload == expected[identity],
                    '범위 CQ: 실제 CR 벡터 ID·본문·native 메타데이터·Release·출처가 다르다')
            _valid_vector(point.vector, dimension, stored=True)
            actual[identity] = point.vector
        if next_offset is None:
            break
        require(str(next_offset) not in offsets and next_offset != offset, 'CR 벡터 페이지 커서가 반복된다')
        offsets.add(str(next_offset))
        offset = next_offset
    require(actual.keys() == expected.keys(), '범위 CQ: 선택 CR 벡터가 빠졌다')
    return actual


def _cosine(left, right):
    return sum(a * b for a, b in zip(left, right)) / math.sqrt(sum(a * a for a in left) * sum(b * b for b in right))


def verify_document_samples(collection: str, document: dict, vectors: dict, point_id) -> list[dict]:
    """Re-encode one native body, or its actual header, per selected CR/Release."""
    rows = document['chunks']
    require(rows, 'CR 문서 벡터 표본을 선택할 실제 청크가 없다')
    samples, stored = {}, {}
    for tdoc, release in sorted({(row['tdocNumber'], row['release']) for row in rows}):
        selected = [row for row in rows if row['tdocNumber'] == tdoc and row['release'] == release]
        target = next((row for row in selected if row.get('chunkType') in ('body', 'body_section')), None)
        if target is None:
            target = next((row for row in selected if row.get('chunkType') == 'header'), None)
        require(target is not None, '선택 CR의 native 본문 또는 header 벡터 표본이 없다')
        # Every bounded chunk has a nonempty text. This is the exact native
        # Phase-8 loader input, including RAN5's text-before-content policy.
        text = target['text'].strip()
        identity = point_id(target['chunkId'])
        require(text and identity not in samples and target['chunkId'] in vectors,
                'CR 문서 벡터 표본의 본문·고유 point ID·저장 벡터가 빠졌다')
        samples[identity] = text
        stored[identity] = vectors[target['chunkId']]
    return sources.verify_document_vector_samples(collection, samples, stored)


def verify_search(client, collection: str, document: dict, vectors: dict, point_id) -> list[dict]:
    """Registered query encoder and exact cosine consistency, without relevance claims."""
    from common.embedding_registry import embed_query_local, encoder_for
    from qdrant_client.models import FieldCondition, Filter, MatchValue, SearchParams
    dimension = encoder_for(collection).dim
    rows = document['chunks']
    identities = sorted({(row['tdocNumber'], row['release']) for row in rows})
    probes = []
    for index, (tdoc, release) in enumerate(identities):
        selected = [row for row in rows if row['tdocNumber'] == tdoc and row['release'] == release]
        target = next((row for row in selected if row.get('chunkType') == 'body'), selected[0])
        query = target['text'][:600]
        vector = embed_query_local(collection, query)
        _valid_vector(vector, dimension)
        checks = [('exact_CR_and_Release', selected, Filter(must=[
            FieldCondition(key='tdocNumber', match=MatchValue(value=tdoc)),
            FieldCondition(key='specReleases', match=MatchValue(value=release))]))]
        if index == 0:
            checks += [('selected_collection', rows, None),
                       ('outside_selected_Release', [], Filter(must=[
                           FieldCondition(key='specReleases', match=MatchValue(value='__outside_selected_CR__'))]))]
        for mode, population, query_filter in checks:
            expected = {point_id(row['chunkId']): row for row in population}
            scores = {identity: _cosine(vector, vectors[row['chunkId']]) for identity, row in expected.items()}
            limit = min(3, len(scores)) if scores else 1
            hits = client.query_points(collection_name=collection, query=vector, query_filter=query_filter,
                search_params=SearchParams(exact=True), limit=limit, with_payload=True).points
            require(len(hits) == min(limit, len(scores)), 'CR exact 검색의 선택·범위 밖 결과 수가 다르다')
            previous = math.inf
            threshold = sorted(scores.values(), reverse=True)[limit - 1] if scores else math.inf
            for hit in hits:
                require(hit.id in scores and math.isfinite(hit.score) and abs(hit.score - scores[hit.id]) <= 1e-5
                        and scores[hit.id] >= threshold - 1e-5 and hit.score <= previous + 1e-5
                        and hit.payload == expected[hit.id],
                        'CR exact 검색의 point ID·payload·cosine·동점 허용 순위가 다르다')
                previous = hit.score
            require(len({hit.id for hit in hits}) == len(hits), 'CR exact 검색에 중복 결과가 있다')
            probes.append({'mode': mode, 'tdocNumber': tdoc, 'release': release, 'hits': len(hits),
                'query_sha256': hashlib.sha256(query.encode()).hexdigest(), 'cosine_tolerance': 1e-5})
    return probes


def embed(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    require_default_write_targets(root, wg)
    document = chunk_document(root, scope, wg)
    run_cli(root, Path(f'scripts/tsg/RAN/formal/{wg}/phase-8/qdrant/01_load_qdrant.py'), '--resume')
    loader = native(wg, 8, 'qdrant/01_load_qdrant.py')
    from qdrant_client import QdrantClient
    from qdrant_client.http.models import PayloadSchemaType
    collection = wg.lower() + '_cr_chunks'
    client = QdrantClient(url=QDRANT_URL, timeout=120)
    try:
        verify_vector_inventory(client, collection, document, loader.generate_point_id)
        for field in ('release', 'specReleases', 'sourceFiles', 'scopeDigest', 'sourceArchiveSha256'):
            client.create_payload_index(collection_name=collection, field_name=field, field_schema=PayloadSchemaType.KEYWORD, wait=True)
    finally:
        client.close()
    return {'collection': collection, 'input_chunks': len(document['chunks']), 'profile': PROFILE,
            'native_loader': f'{wg}/phase-8:registered_local_encoder_and_Qdrant_generation'}


def expected_graph_edges(records: list[dict]) -> set[tuple[str, str, str, str, str]]:
    edges = set()
    for row in records:
        tdoc, pack = row['tdoc_number'], row['cr_pack_id']
        edges.add(('BELONGS_TO_CR_PACK', 'CR', tdoc, 'CRPack', pack))
        edges.add(('HAS_CR', 'CRPack', pack, 'CR', tdoc))
        edges.add(('MODIFIES', 'CR', tdoc, 'Spec', row['spec_number']))
        edges.add(('TARGET_RELEASE', 'CR', tdoc, 'Release', row['release']))
        for field, relation in (('affects_core_spec', 'AFFECTS_CORE_SPEC'),
                                ('affects_test_spec', 'AFFECTS_TEST_SPEC'), ('affects_om_spec', 'AFFECTS_OM_SPEC')):
            for spec in row.get(field, []):
                edges.add((relation, 'CR', tdoc, 'Spec', spec))
    return edges


def verify_graph_inventory(scope: dict, records: list[dict], packs: dict[str, str | None], nodes, edges) -> dict:
    """Compare every graph node, native document value and directed edge exactly."""
    expected_crs = {row['tdocNumber']: row for row in graph_values(records)}
    wanted_edges = expected_graph_edges(records)
    spec_numbers = {row['spec_number'] for row in records} | {
        spec for row in records for field in ('affects_core_spec', 'affects_test_spec', 'affects_om_spec')
        for spec in row.get(field, [])}
    expected = {('CR', identity) for identity in expected_crs} | {('CRPack', identity) for identity in packs}
    expected |= {('Spec', spec) for spec in spec_numbers} | {('Release', row['release']) for row in records}
    require(Counter((row['kind'], row['identity']) for row in nodes) == Counter(expected),
            '범위 CQ: 실제 CR KG 노드 집합·중복·자료 종류가 선택과 다르다')
    for row in nodes:
        require(row.get('labels') == [row['kind']], '범위 CQ: 실제 CR KG의 native label 집합이 다르다')
        values = row['properties']
        if row['kind'] == 'CR':
            require(all(values.get(key) == value for key, value in expected_crs[row['identity']].items())
                    and values.get('scopeDigest') == bs.selection_digest(scope)
                    and values.get('validationProfile') == PROFILE,
                    '범위 CQ: 실제 CR KG의 native 신원·서식 값·Release·출처 범위가 다르다')
        elif row['kind'] == 'CRPack':
            require((values.get('tsgMeeting') or None) == (packs[row['identity']] or None),
                    '범위 CQ: 실제 CR 팩의 native 표지 회의 값이 다르다')
        elif row['kind'] == 'Spec':
            require(values.get('specRelease') is None and values.get('id') == _uri('spec', row['identity']),
                    '범위 CQ: CR 문서가 참조한 Spec 허브 신원이 다르다')
        elif row['kind'] == 'Release':
            require(values.get('id') == _uri('release', row['identity']), '범위 CQ: CR의 실제 Release 신원이 다르다')
    actual_edges = Counter((row['relation'], row['source_kind'], row['source'], row['target_kind'], row['target']) for row in edges)
    require(actual_edges == Counter(wanted_edges),
            '범위 CQ: CR 팩·규격·Release·cross-spec 간선의 방향·중복·끝점이 native 근거와 다르다')
    return {'nodes': len(expected), 'relationships': len(wanted_edges), 'documents': len(records)}


def cq(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    documents = instance_documents(root, scope, wg)
    records = parsed_documents(root, scope, wg)
    chunks = chunk_document(root, scope, wg)
    pack_nodes = next(document for document in documents
                      if any(node.get('@type') in ('CRPack', 'tdoc:CRPack') for node in document['@graph']))['@graph']
    packs = {node['tdoc:crPackId']: node.get('tdoc:tsgMeeting') for node in pack_nodes}
    from common import credentials
    from neo4j import GraphDatabase
    kind = "CASE WHEN n:CR THEN 'CR' WHEN n:CRPack THEN 'CRPack' WHEN n:Spec THEN 'Spec' WHEN n:Release THEN 'Release' ELSE 'outside' END"
    identity = 'coalesce(n.tdocNumber,n.crPackId,n.specNumber,n.releaseName)'
    with GraphDatabase.driver(neo4j_uri(wg), auth=credentials.neo4j_auth()) as driver:
        with driver.session(default_access_mode='READ') as session:
            def read(tx):
                nodes = list(tx.run(f'MATCH (n) RETURN {kind} AS kind,{identity} AS identity,labels(n) AS labels,properties(n) AS properties'))
                edges = list(tx.run('MATCH (s)-[r]->(t) RETURN type(r) AS relation,'
                    + kind.replace('n:', 's:') + ' AS source_kind,' + identity.replace('n.', 's.') + ' AS source,'
                    + kind.replace('n:', 't:') + ' AS target_kind,' + identity.replace('n.', 't.') + ' AS target'))
                return nodes, edges
            nodes, edges = session.execute_read(read)
    graph = verify_graph_inventory(scope, records, packs, nodes, edges)
    from qdrant_client import QdrantClient
    collection = wg.lower() + '_cr_chunks'
    loader = native(wg, 8, 'qdrant/01_load_qdrant.py')
    client = QdrantClient(url=QDRANT_URL, timeout=120)
    try:
        vectors = verify_vector_inventory(client, collection, chunks, loader.generate_point_id)
        document_samples = verify_document_samples(collection, chunks, vectors, loader.generate_point_id)
        probes = verify_search(client, collection, chunks, vectors, loader.generate_point_id)
    finally:
        client.close()
    return {'passed': True, 'profile': PROFILE, **graph, 'vector_chunks': len(vectors), 'search_probes': probes,
            'document_vector_samples': document_samples,
            'search_validation': 'same stored vectors, registered query encoder, exact cosine ranking',
            'retrieval_relevance_evaluation': False,
            'full_corpus_CQ_executed': False, 'TS_section_reconciliation': 'full_build_workflow',
            'meeting_decisions': 'separate_material_workflow',
            'questions': [{'id': key, 'passed': True} for key in
                ('official_pack_SHA', 'native_WG_and_target_Release_intersection', 'native_CR_form_values',
                 'CRPack_membership_and_cross_spec', 'native_changed_body_vector_join', 'local_selected_release_search')]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--action', choices=ACTIONS, required=True)
    parser.add_argument('--wg', choices=WGS, required=True)
    args = parser.parse_args(argv)
    try:
        require_inherited_lock(ROOT)
        scope = bs.load_contract(ROOT)
        require(scope is not None, '제한 구축 범위가 없다')
        wg = selected_wg(scope, args.wg)
        state_path = ROOT / 'logs/common/bootstrap/state.json'
        relative_file(ROOT, state_path)
        state = json.loads(state_path.read_text())
        key = f'bounded.cr.{args.action}@{wg}'
        require(state.get('context', {}).get('scope') == scope
                and state.get('steps', {}).get(key, {}).get('status') == 'running',
                '제한 CR 처리기는 실행기의 고정 범위·running 단계 안에서 실행한다')
        result = globals()[args.action](ROOT, scope, wg)
        save_json(ROOT, paths(ROOT, scope, wg)['work'] / 'receipts' / (args.action + '.json'), {
            'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg, 'kind': 'CR',
            'action': args.action, 'result': result})
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (Refused, OSError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile) as error:
        message = str(error) if isinstance(error, Refused) else type(error).__name__
        print(f'제한 CR 구축 거절: {message}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
