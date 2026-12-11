#!/usr/bin/env python3
"""capability_source_bootstrap.py — bootstrap source-bound capability rows.

Spec: Phase-7 physical rows, selected TS edition and exact section ownership.
Ontology: literal members share a source definition while retaining their names.
Cycle: selected downloaded Word source → producer-owned tables → exclusive ledger.
배경: first installation derives its own source receipts from downloaded bytes.
사용: prepare(root, wg='RAN2', spec='38.306', publish=True) before native_chunks(root).
LLM 호출: 없음. No database, tokenizer, model, history or download access.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from zipfile import ZipFile

from lxml import etree

_CODE_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
_COMMON = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(_COMMON), str(_COMMON / 'phase-0')]
import docx_text as d
from docx_search_styles import SearchStyles
import ts_release_slots
import ts_search_renderer
import capability_source_rows as native

_PARSER = _COMMON.parent / 'RAN2/phase-7/ts-parser/01_parse_ts_sections.py'
_HEADERS = frozenset(('Definitions for parameters', 'Descriptions for parameters'))
KIND = 'source_bootstrap'


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _rules():
    """Bind the actual producer, accepted Word reader and source-selection rules."""
    paths = {Path(__file__).resolve(), _PARSER, Path(native.__file__).resolve(),
        Path(ts_release_slots.__file__).resolve(), Path(ts_search_renderer.__file__).resolve()}
    for name in ('docx_text.py', 'docx_search_styles.py', 'docx_search_fragments.py',
                 'ts_search_presentation.py', 'ts_section_number.py', 'docx_pick.py',
                 'symbol_fonts.py', 'metafile_text.py', 'ole_equation.py', 'ole_cfb.py',
                 'mtef.py', 'mtef_linear.py'):
        paths.add(_COMMON / name)
    for module in (d.docx_reader, d.doc_fields):
        paths.add(Path(module.__file__).resolve())
    return {p.relative_to(_CODE_ROOT).as_posix(): _sha(p.read_bytes()) for p in sorted(paths)}


def _safe(root, path):
    """Require ordinary in-root paths, including every existing parent."""
    path = Path(path)
    if not path.is_absolute():
        path = root / path
    if not path.is_relative_to(root):
        raise ValueError('capability path is outside the source root')
    for parent in (path, *path.parents):
        if parent == root:
            break
        if parent.is_symlink():
            raise ValueError('capability source or ledger has a symlink')
    if path.resolve().is_relative_to(root) is False:
        raise ValueError('capability path resolves outside the source root')
    return path


def _inputs(root, wg, spec):
    spec_root = root / f'data/corpus/tsg/RAN/formal/TS/{wg}/source/{spec}'
    _safe(root, spec_root)
    selected = ts_release_slots.latest_release(spec_root)
    if selected is None:
        raise ValueError('selected capability TS has no downloaded body')
    release, parts = selected
    if len(parts) != 1:
        raise ValueError('capability source needs one unambiguous Word body')
    source = _safe(root, parts[0])
    if not source.is_file() or source.suffix.lower() != '.docx':
        raise ValueError('capability source is not an ordinary DOCX file')
    raw = source.read_bytes()
    scope_path = _safe(root, _note_scope_path(root, wg, spec))
    scope = ({'path': scope_path.relative_to(root).as_posix(),
              'sha256': _sha(scope_path.read_bytes())} if scope_path.exists() else None)
    return {'source': {'path': source.relative_to(root).as_posix(), 'sha256': _sha(raw),
                       'bytes': len(raw), 'release': release}, 'rules': _rules(),
            'noteScopeInput': scope}


def _assert_inputs(root, wg, spec, before):
    if _inputs(root, wg, spec) != before:
        raise ValueError('capability source selection or rules changed before publication')


def _parser():
    name = '_capability_bootstrap_ran2_source_parser'
    spec = importlib.util.spec_from_file_location(name, _PARSER)
    module = importlib.util.module_from_spec(spec)
    # dataclasses inspect their defining module while the actual producer loads.
    previous = sys.modules.get(name)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
    return module


def _owner_data(source, tree, spec, parser):
    """Use the real producer's table allocation, refusing ambiguous text matches."""
    sections, _ = parser._parse_part(spec, source, parser.ts_section_number.HeadingSequence())
    owners = defaultdict(dict)
    for section in sections:
        if section.is_void:
            continue
        for text in section.table_texts:
            owners[text][section.section_id] = section
    quotes = defaultdict(set)
    w = '{' + d.W_NS + '}'
    body = tree.find(w + 'body')
    for paragraph in d.iter_blocks(body):
        if paragraph.tag != w + 'p':
            continue
        primary = d.final_text(paragraph)
        number, title = parser.parse_heading_text(primary, '')
        for section in sections:
            if (number, title) == (section.section_number, section.section_title):
                quotes[section.section_id].add(d.chunk_text(paragraph).strip())

    @ts_search_renderer.document_styles
    def table_texts(_spec, path):
        return [parser.extract_table_cell_text(t) for t in tree.findall('.//' + w + 'tbl')]

    return owners, quotes, table_texts(spec, source)


def _note(table, styles):
    """Carry the immediately governing NOTE using the native reader's contract."""
    w = '{' + d.W_NS + '}'
    siblings = list(table.getparent())
    for child in siblings[siblings.index(table) + 1:]:
        if child.tag != w + 'p':
            return None
        plain = d.chunk_text(child).strip()
        if not plain:
            continue
        if plain.upper().startswith('NOTE'):
            return {'sourcePlain': plain, 'text': styles.read(child).strip()}
        return None
    return None


def _note_scope_path(root, wg, spec):
    # Authored interpretation is shipped configuration, not a local parsed ledger.
    return root / f'ontology/config/tsg/RAN/formal/{wg}/capability_source_note_scopes.json'


def _note_scope_matches(record, note):
    """Bind local source text through its exact digest or a local legacy quote."""
    plain = record.get('noteSourcePlain')
    digest = record.get('noteSourcePlainSHA256')
    if plain is None and digest is None:
        return False
    if plain is not None and plain != note['sourcePlain']:
        return False
    if digest is not None and digest != _sha(note['sourcePlain'].encode('utf-8')):
        return False
    return True


def _note_rows(root, wg, spec, inputs, table_index, table_sha, note, selected):
    """Bind a following NOTE to explicitly reviewed rows, never every neighbour.

    A one-row table has one possible row owner. Multirow scope requires an
    independent source annotation fixing the source bytes, table XML, exact
    NOTE and every eligible literal row identity. Missing annotations fail
    before any first-install ledger publication.
    """
    if note is None:
        return set()
    if len(selected) == 1:
        return {selected[0][0]}
    scope_input = inputs.get('noteScopeInput')
    if scope_input is None:
        raise ValueError('existing capability ledger differs or first source NOTE scope is unreviewed')
    path = _safe(root, scope_input['path'])
    raw = path.read_bytes()
    if _sha(raw) != scope_input['sha256']:
        raise ValueError('capability NOTE scope changed during generation')
    scopes = json.loads(raw)
    if (scopes.get('schema'), scopes.get('wg'), scopes.get('spec')) != (1, wg, spec):
        raise ValueError('capability NOTE scope has a different source identity')
    found = [r for r in scopes.get('records', [])
             if r.get('sourcePath') == inputs['source']['path']
             and r.get('sourceSHA256') == inputs['source']['sha256']
             and r.get('table') == table_index
             and r.get('sourceTableXMLSHA256') == table_sha
             and _note_scope_matches(r, note)]
    if len(found) != 1:
        raise ValueError('existing capability ledger differs or first source NOTE scope is unreviewed')
    row_labels = {ri: label for ri, _header, label in selected}
    eligible = found[0].get('rows', [])
    if not eligible or any(row_labels.get(r.get('acceptedRow')) != r.get('nativeLabel')
                           for r in eligible):
        raise ValueError('capability NOTE scope row identity differs from the source')
    indices = [r['acceptedRow'] for r in eligible]
    if len(indices) != len(set(indices)):
        raise ValueError('capability NOTE scope repeats a physical row')
    return set(indices)


def _cover_version(tree, spec, release):
    w = '{' + d.W_NS + '}'
    cover = '\n'.join(d.final_text(p) for p in tree.findall('.//' + w + 'p')[:80])
    versions = set(re.findall(r'3GPP\s+TS\s+' + re.escape(spec) +
                             r'\s+V\s*(\d+\.\d+\.\d+)(?![\d.])', cover, re.I))
    if len(versions) != 1:
        raise ValueError('capability source cover has no unique TS edition')
    version = versions.pop()
    if release != 'Rel-' + version.split('.')[0]:
        raise ValueError('capability source cover edition differs from selected release')
    return version


def _build(root, wg, spec, inputs):
    source = root / inputs['source']['path']
    with ZipFile(source) as archive:
        tree = etree.fromstring(d.zip_part(archive, 'word/document.xml'),
                                etree.XMLParser(huge_tree=True, resolve_entities=False))
        styles = SearchStyles(etree.fromstring(d.zip_part(archive, 'word/styles.xml'),
                                               etree.XMLParser(resolve_entities=False)))
    w = '{' + d.W_NS + '}'
    version = _cover_version(tree, spec, inputs['source']['release'])
    parser = _parser()
    owners, quotes, table_texts = _owner_data(source, tree, spec, parser)
    physical_text_counts = Counter(table_texts)
    records, tables_with_rows = [], set()
    identities = defaultdict(int)
    for ti, table in enumerate(tree.findall('.//' + w + 'tbl')):
        base = native.table_rows(table, d.chunk_text)
        search = native.table_rows(table, styles.read)
        if len(base) != len(search):
            raise ValueError('capability source presentation changed row cardinality')
        header = None
        selected = []
        for ri, cells in enumerate(search):
            if not any(cells):
                continue
            if cells[0] in _HEADERS:
                if len(cells) < 3 or cells[1:3] != ['Per', 'M']:
                    raise ValueError('capability table has an unsupported header')
                header = ri
                continue
            if header is not None:
                if len(cells) != len(search[header]) or not any(cells[1:]):
                    raise ValueError('capability definition row has ambiguous source columns')
                label = cells[0].splitlines()[0].strip() if cells[0].strip() else ''
                native.literal_members(label)
                selected.append((ri, header, label))
        if not selected:
            continue
        possible = owners.get(table_texts[ti], {})
        if len(possible) != 1 or physical_text_counts[table_texts[ti]] != 1:
            raise ValueError('capability physical table has no unique producer section owner')
        owner = next(iter(possible.values()))
        source_quotes = quotes[owner.section_id]
        if len(source_quotes) != 1:
            raise ValueError('capability section owner has no unique native heading quotation')
        heading = next(iter(source_quotes))
        section = {'sectionId': owner.section_id, 'sectionNumber': owner.section_number,
                   'sectionTitle': owner.section_title, 'level': owner.level}
        table_sha = _sha(etree.tostring(table))
        note = _note(table, styles)
        note_rows = _note_rows(root, wg, spec, inputs, ti, table_sha, note, selected)
        for ri, hi, label in selected:
            baseline, body = native.row_line(base[ri]), native.row_line(search[ri])
            text = 'Columns: ' + native.row_line(search[hi]) + '\n' + body
            if ri in note_rows:
                text += '\n' + note['text']
            identities[(owner.section_number, label)] += 1
            sequence = identities[(owner.section_number, label)]
            record = {'sourceUnitKey': {'sourcePath': inputs['source']['path'],
                'sourceSHA256': inputs['source']['sha256'], 'table': ti, 'acceptedRow': ri,
                'sectionId': owner.section_id, 'sectionNumber': owner.section_number},
                'headerRow': hi, 'sourceTableXMLSHA256': table_sha,
                'sourceHeadingQuote': heading, 'sourceBaseRowSHA256': _sha(baseline.encode()),
                'sourceSearchRowSHA256': _sha(body.encode()), 'nativeLabel': label,
                'expectedSearchTextSHA256': _sha(text.encode()), 'section': dict(section),
                'chunkId': f'{spec}-cap-{owner.section_number}-{label}-{sequence:03d}',
                'sourceLocator': f'word/document.xml table {ti} accepted row {ri}'}
            if ri in note_rows:
                record['governingNote'] = dict(note)
            records.append(record)
            tables_with_rows.add(ti)
    if not records:
        raise ValueError('selected capability source has no validated definition rows')
    return {'schema': 1, 'kind': KIND, 'wg': wg, 'spec': spec,
        'source': {**inputs['source'], 'version': version},
        'editionPolicy': 'latest selected downloaded release, exact native cover and source bytes',
        'expectedSourceRows': len(records), 'expectedSourceTables': len(tables_with_rows),
        'sourceRulesSHA256': inputs['rules'],
        'sourceNoteScopeInput': inputs.get('noteScopeInput'), 'records': records}


def _identity(path):
    try:
        stat = path.lstat()
        return stat.st_dev, stat.st_ino
    except FileNotFoundError:
        return None


def _publish(root, path, encoded, fence):
    _safe(root, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _safe(root, path)
    fd, temporary = tempfile.mkstemp(prefix='.capability-source-', suffix='.tmp', dir=path.parent)
    temporary = Path(temporary)
    temporary_id, owned_id = _identity(temporary), None
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        fence()
        _safe(root, path)
        try:
            os.link(temporary, path)
            owned_id = temporary_id
        except FileExistsError:
            _safe(root, path)
            if path.read_bytes() != encoded:
                raise ValueError('existing capability ledger differs; preserve it for explicit review')
        fence()
        _safe(root, path)
        if path.read_bytes() != encoded:
            raise ValueError('capability ledger changed during publication')
        return path
    except BaseException:
        try:
            if (owned_id is not None and _identity(path) == owned_id
                    and path.read_bytes() == encoded and _identity(path) == owned_id):
                path.unlink()
        except OSError:
            # An unreadable or concurrently removed ledger must not mask the original failure.
            pass
        raise
    finally:
        if _identity(temporary) == temporary_id:
            temporary.unlink()


def prepare(root, wg='RAN2', spec='38.306', *, publish=True):
    """Create or validate a bootstrap ledger, preserving authored legacy bytes.

    Legacy validation binds only its identity to the selected source edition.
    The caller must replay native_chunks immediately afterward to validate every
    physical row before any database or artifact write. This helper loads no
    tokenizer and preserves authored IDs and database maintenance receipts.
    With publish=False, a fresh ledger is returned in memory; existing ledgers
    still undergo the same source identity and byte preservation checks.
    """
    root = Path(root).resolve()
    path = _safe(root, native.ledger_path(root, wg, spec))
    inputs = _inputs(root, wg, spec)
    fence = lambda: _assert_inputs(root, wg, spec, inputs)
    if path.exists():
        raw = path.read_bytes()
        existing = json.loads(raw)
        if 'kind' not in existing and 'sourceRulesSHA256' not in existing:
            with ZipFile(root / inputs['source']['path']) as archive:
                tree = etree.fromstring(d.zip_part(archive, 'word/document.xml'),
                                        etree.XMLParser(huge_tree=True, resolve_entities=False))
            version = _cover_version(tree, spec, inputs['source']['release'])
            source = existing.get('source')
            expected = {**inputs['source'], 'version': version}
            if (existing.get('schema'), existing.get('wg'), existing.get('spec')) != (1, wg, spec) or (
                    not isinstance(source, dict) or any(source.get(k) != expected[k]
                    for k in ('path', 'sha256', 'version', 'release'))):
                raise ValueError('legacy capability ledger differs from selected source identity')
            fence()
            _safe(root, path)
            if path.read_bytes() != raw:
                raise ValueError('existing capability ledger changed during validation')
            return path
    ledger = _build(root, wg, spec, inputs)
    fence()
    if path.exists():
        raw = path.read_bytes()
        if json.loads(raw) != ledger:
            raise ValueError('existing capability ledger differs; preserve it for explicit review')
        fence()
        if path.read_bytes() != raw:
            raise ValueError('existing capability ledger changed during validation')
        return path
    if not publish:
        return ledger
    encoded = (json.dumps(ledger, ensure_ascii=False, indent=2) + '\n').encode()
    return _publish(root, path, encoded, fence)
