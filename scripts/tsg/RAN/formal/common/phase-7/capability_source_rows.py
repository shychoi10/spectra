#!/usr/bin/env python3
"""capability_source_rows.py — reconstruct complete capability definition rows.

Spec: Phase-7 native table row, stable identity and local encoder contracts.
Ontology: a joint row indexes literal members of one source definition; values
and entities of different members are not equated.
Cycle: frozen source/owner ledger → accepted table cells → source-bound payloads.
배경: prose-start detection attached valid rows to neighbours or discarded them.
사용: native_chunks(root, wg='RAN2', spec='38.306'); original TS chunks stay intact.
LLM 호출: 없음. Source edition and signal-name release suffix are separate fields.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile

from lxml import etree

ROOT = Path(__file__).resolve().parents[6]
sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(ROOT / 'scripts/common')]
import docx_text as d
from docx_search_styles import SearchStyles
from common.chunker import count_tokens


def sha_bytes(value):
    return hashlib.sha256(value).hexdigest()


def digest(value):
    return sha_bytes(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode())


def point_id(cid):
    return int(hashlib.md5(cid.encode()).hexdigest()[:16], 16)


def ledger_path(root, wg='RAN2', spec='38.306'):
    if (wg, spec) != ('RAN2', '38.306'):
        raise ValueError('no source-bound capability row ledger for this WG/spec')
    return Path(root) / 'ontology/input/tsg/RAN/formal/TS' / wg / 'capability_source_rows.json'


def row_line(cells):
    """Preserve column positions, including empty cells and nested row separators."""
    return ' | '.join(' '.join(part for part in c.split('\n') if part).strip() for c in cells)


def table_rows(table, read):
    def nested(rows):
        return [' ; '.join(row_line(row) for row in rows if any(row))]
    return d.table_rows(table, para=lambda p: d.boxed_text(p, read=read), nested=nested)


def literal_members(label):
    members = [part.strip() for part in re.split(r'[,/]', label)]
    if not members or any(not re.fullmatch(r'[A-Za-z][A-Za-z0-9-]+', m) for m in members):
        raise ValueError('unsupported source label; a literal member must be explicit')
    if len(set(members)) != len(members):
        raise ValueError('repeated literal member in source label')
    return members


def native_chunks(root=ROOT, wg='RAN2', spec='38.306', *, manifest=None,
                  manifest_bytes=None, source_snapshots=None):
    root = Path(root).resolve()
    path = Path(manifest) if manifest else ledger_path(root, wg, spec)
    ledger = json.loads(path.read_bytes() if manifest_bytes is None else manifest_bytes)
    if (ledger['schema'], ledger['wg'], ledger['spec']) != (1, wg, spec):
        raise ValueError('capability source ledger identity mismatch')
    source = ledger['source']
    relative_source = Path(source['path'])
    source_path = (root / relative_source).resolve()
    if relative_source.is_absolute() or not source_path.is_relative_to(root):
        raise ValueError('capability source path must remain relative to its selected root')
    source_bytes = (source_path.read_bytes() if source_snapshots is None
                    else source_snapshots[source_path])
    if sha_bytes(source_bytes) != source['sha256']:
        raise ValueError('capability source SHA changed; re-adjudicate the selected edition')
    records = ledger['records']
    if len(records) != ledger['expectedSourceRows']:
        raise ValueError('source row population differs from ledger')
    # Parse exactly the payload whose source hash was checked above.
    with zipfile.ZipFile(io.BytesIO(source_bytes)) as archive:
        tree = etree.fromstring(d.zip_part(archive, 'word/document.xml'), etree.XMLParser(huge_tree=True, resolve_entities=False))
        styles = SearchStyles(etree.fromstring(d.zip_part(archive, 'word/styles.xml'), etree.XMLParser(huge_tree=True, resolve_entities=False)))
    w = '{' + d.W_NS + '}'
    tables = tree.findall('.//' + w + 'tbl')
    # Primary cover text validates the selected edition independently of member tags.
    cover = '\n'.join(d.final_text(p) for p in tree.findall('.//' + w + 'p')[:80])
    version_pattern = r'3GPP\s+TS\s+' + re.escape(spec) + r'\s+V\s*' + re.escape(source['version']) + r'(?![\d.])'
    if not re.search(version_pattern, cover, re.I) or source['release'] != 'Rel-' + source['version'].split('.')[0]:
        raise ValueError('selected source cover/version/release mismatch')
    for record in records:
        coordinates = (record['sourceUnitKey']['table'], record['sourceUnitKey']['acceptedRow'], record['headerRow'])
        if any(type(index) is not int or index < 0 for index in coordinates):
            raise ValueError('source row coordinate must be a nonnegative integer')
        if coordinates[0] >= len(tables):
            raise ValueError('source table coordinate is outside the document')
    selected = {r['sourceUnitKey']['table'] for r in records}
    if len(selected) != ledger['expectedSourceTables']:
        raise ValueError('source table population differs from ledger')
    base, search, table_hashes = {}, {}, {}
    for ti in sorted(selected):
        table_hashes[ti] = sha_bytes(etree.tostring(tables[ti]))
        base[ti] = table_rows(tables[ti], d.chunk_text)
        search[ti] = table_rows(tables[ti], styles.read)
        if len(base[ti]) != len(search[ti]):
            raise ValueError('source presentation changed accepted row cardinality')
    headings = {d.chunk_text(p).strip() for p in tree.findall('.//' + w + 'p')}
    chunks, keys, ids = [], set(), set()
    for record in records:
        key = record['sourceUnitKey']
        ti, ri, hi = key['table'], key['acceptedRow'], record['headerRow']
        if ri >= len(search[ti]) or hi >= len(search[ti]):
            raise ValueError('source row coordinate is outside the physical table')
        identity = (ti, ri)
        if identity in keys or key['sourcePath'] != source['path'] or key['sourceSHA256'] != source['sha256']:
            raise ValueError('duplicate row or cross-source row identity')
        keys.add(identity)
        if table_hashes[ti] != record['sourceTableXMLSHA256']:
            raise ValueError('physical table XML differs from source owner ledger')
        if record['sourceHeadingQuote'].strip() not in headings:
            raise ValueError('adjudicated source owner heading is absent')
        cells, header = search[ti][ri], search[ti][hi]
        baseline, body = row_line(base[ti][ri]), row_line(cells)
        if sha_bytes(baseline.encode()) != record['sourceBaseRowSHA256'] or sha_bytes(body.encode()) != record['sourceSearchRowSHA256']:
            raise ValueError('source row cell content mismatch')
        label = cells[0].splitlines()[0].strip()
        if label != record['nativeLabel'] or len(header) != len(cells):
            raise ValueError('native label or source column alignment mismatch')
        if header[0] not in {'Definitions for parameters', 'Descriptions for parameters'} or header[1:3] != ['Per', 'M']:
            raise ValueError('source definition header mismatch')
        text = 'Columns: ' + row_line(header) + '\n' + body
        note = record.get('governingNote')
        if note:
            tab = tables[ti]
            following = list(tab.getparent())[list(tab.getparent()).index(tab) + 1:]
            note_paragraph = None
            for child in following:
                if child.tag != w + 'p':
                    break
                plain = d.chunk_text(child).strip()
                if not plain:
                    continue
                if plain == note['sourcePlain'] and plain.upper().startswith('NOTE'):
                    note_paragraph = child
                break
            if note_paragraph is None or styles.read(note_paragraph).strip() != note['text']:
                raise ValueError('actual governing NOTE changed or moved')
            text += '\n' + note['text']
        if sha_bytes(text.encode()) != record['expectedSearchTextSHA256']:
            raise ValueError('source-backed presentation differs from adjudicated row')
        section, cid = record['section'], record['chunkId']
        if section['sectionId'] != key['sectionId'] or section['sectionNumber'] != key['sectionNumber'] or point_id(cid) in ids:
            raise ValueError('source owner or stable point identity mismatch')
        ids.add(point_id(cid))
        members = literal_members(label)
        receipt = {'sourcePath': source['path'], 'sourceSHA256': source['sha256'],
            'sourceVersion': source['version'], 'sourceRelease': source['release'],
            'editionPolicy': ledger['editionPolicy'], 'table': ti, 'acceptedRow': ri,
            'headerRow': hi, 'locator': record['sourceLocator'], 'sourceSectionId': section['sectionId'],
            'headerCells': header, 'rowCells': cells, 'rowTextSHA256': sha_bytes(body.encode()),
            'searchTextSHA256': sha_bytes(text.encode()), 'tableXMLSHA256': record['sourceTableXMLSHA256']}
        chunks.append({'chunkId': cid, 'sectionId': cid.rsplit('-', 1)[0], 'specNumber': spec,
            'specReleases': [source['release']], 'isLatest': True,
            'sectionNumber': section['sectionNumber'], 'sectionTitle': section['sectionTitle'],
            'level': section['level'], 'parentSectionId': section['sectionId'], 'chunkIndex': 1,
            'totalChunks': 1, 'text': text, 'tokenCount': count_tokens(text),
            'capability': {'feature': label, 'members': members,
                'memberRelation': 'literal_member_of_joint_source_definition' if len(members) > 1 else 'literal_source_label',
                'spec': spec, 'source': receipt}})
    if sha_bytes(source_path.read_bytes()) != source['sha256']:
        raise ValueError('source changed during capability reconstruction')
    return chunks
