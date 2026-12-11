#!/usr/bin/env python3
"""Exercise bounded formal inputs through the existing Phase-0/1/2/4/5/6 code.

Spec: docs/common/process/internal_install_guide.md (representative smoke scope).
Cycle: pinned official files -> production parsers/generators -> isolated loaders.
The caller owns the private work identity, services and cleanup. Plans perform no
I/O; run_step writes only inside that private source copy. No LLM API is used.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import zipfile

FORMAL = Path('scripts/tsg/RAN/formal/RAN1')
CR_CACHE_BUILDER = Path('scripts/tsg/RAN/formal/common/cr_hybrid_search.py')
CR_CACHE_STATE = Path('logs/common/bootstrap/formal/cr-search')
MAX_INPUT_BYTES = 8 << 20
MAX_EXPANDED_BYTES = 48 << 20
KINDS = {'meeting_list', 'report', 'tdoc', 'cr', 'tr'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def relative(value):
    require(isinstance(value, str) and value and '\\' not in value,
            'formal sample requires a POSIX relative path')
    path = PurePosixPath(value)
    require(not path.is_absolute() and '..' not in path.parts and '.' not in path.parts,
            'formal sample path escapes its work tree')
    return Path(path)


def safe(root, value):
    path = root / relative(value)
    require(path.resolve().is_relative_to(root.resolve()) and
            not any(p.is_symlink() for p in [path, *path.parents]),
            'formal sample path is a symlink or leaves the work tree')
    return path


def validate_profile(profile):
    """Validate bounded transport, identities and placement before any writes."""
    data = profile.get('formal_samples')
    require(isinstance(data, dict) and data.get('wg') == 'RAN1',
            'formal smoke requires explicit RAN1 formal_samples')
    require(data.get('meeting') == 'TSGR1_115' and data.get('meeting_id') == 'RAN1#115',
            'formal smoke supports the pinned RAN1#115 representative meeting')
    rows = data.get('inputs')
    require(isinstance(rows, list) and 5 <= len(rows) <= 6,
            'formal smoke requires five input kinds and one or two body TDocs')
    counts = Counter(row.get('kind') for row in rows if isinstance(row, dict))
    require(set(counts) == KINDS and all(counts[k] == 1 for k in KINDS - {'tdoc'})
            and 1 <= counts['tdoc'] <= 2, 'formal smoke input kinds/counts differ')
    total, paths, urls = 0, set(), set()
    for row in rows:
        require(isinstance(row, dict), 'formal smoke input must be an object')
        url = urlsplit(row.get('url', ''))
        require(url.scheme == 'https' and url.netloc == 'www.3gpp.org' and
                not url.query and not url.fragment and not url.username,
                'formal smoke requires an exact official HTTPS URL')
        size = row.get('bytes')
        require(type(size) is int and 0 < size <= MAX_INPUT_BYTES and
                re.fullmatch(r'[0-9a-f]{64}', row.get('sha256', '')),
                'formal smoke requires a positive bounded size and SHA256')
        source = relative(row.get('source_path'))
        name = unquote(PurePosixPath(url.path).name)
        require(source.name == name and str(source) not in paths and row['url'] not in urls,
                'formal smoke source filename/identity is duplicated or differs')
        prefix = '/ftp/tsg_ran/WG1_RL1/TSGR1_115/'
        expected = {
            'meeting_list': prefix + 'Docs/TDoc_List_Meeting_RAN1%23115.xlsx',
            'report': prefix + 'Report/Final_Minutes_report_RAN1%23115_v100.zip',
            'tdoc': prefix + 'Docs/' + name,
            'cr': '/ftp/tsg_ran/TSG_RAN/TSGR_102/Docs/RP-233707.zip',
            'tr': '/ftp/Specs/archive/38_series/38.867/38867-i00.zip',
        }[row['kind']]
        require(url.path == expected, 'formal smoke URL is outside its selected official scope')
        base = Path('data/corpus/tsg/RAN/formal')
        wanted = {
            'meeting_list': base / 'meetings/RAN1/source/TSGR1_115/Docs' / name,
            'tdoc': base / 'meetings/RAN1/source/TSGR1_115/Docs' / name,
            'report': base / 'meetings/RAN1/source/TSGR1_115/Report' / name,
            'cr': base / 'change-requests/RAN1/source/Rel-18/TSG' / name,
            'tr': base / 'TR/RAN1/source/38.867' / name,
        }[row['kind']]
        require(source == wanted, 'formal smoke source placement differs from the WG layout')
        if row['kind'] == 'tdoc':
            require(re.fullmatch(r'R1-\d{7}\.zip', name) and
                    row.get('tdoc_number') == name[:-4], 'formal smoke TDoc identity differs')
        if row['kind'] in {'report', 'tdoc', 'tr'}:
            member = relative(row.get('docx_member'))
            require(member.suffix == '.docx', 'formal smoke requires the original DOCX member')
        total += size
        paths.add(str(source)); urls.add(row['url'])
    require(total <= MAX_INPUT_BYTES, 'formal sample set exceeds its total download bound')
    return data


def plan(profile):
    """Return execution order; the integrating runner adds service prerequisites."""
    validate_profile(profile)
    steps = []

    def add(name, *, argv=None, after=(), service=None, gpu=False):
        steps.append({'id': 'formal.' + name,
                      'after': list(after), 'service': service, 'gpu': gpu,
                      'adapter': argv is None, **({'argv': argv} if argv else {})})

    add('p0.inputs')
    add('p1.jsonld', after=['formal.p0.inputs'])
    add('p1.load', argv=[str(FORMAL / 'phase-1/neo4j/01_load_kg.py')],
        after=['formal.p1.jsonld'], service='neo4j')
    add('p2.parse', after=['formal.p0.inputs'])
    add('p2.jsonld', after=['formal.p1.jsonld', 'formal.p2.parse'])
    for suffix, script in [('decisions', '01_load_decisions.py'),
                           ('roles', '02_load_roles.py'), ('embedded', '03_load_embedded.py')]:
        add('p2.load.' + suffix, argv=[str(FORMAL / 'phase-2/neo4j' / script)],
            after=['formal.p1.load', 'formal.p2.jsonld'], service='neo4j')
    add('p4.parse', after=['formal.p0.inputs'])
    add('p4.jsonld', after=['formal.p1.jsonld', 'formal.p4.parse', 'p3.jsonld.validate'])
    add('p4.load', argv=[str(FORMAL / 'phase-4/neo4j/01_load_cr_ontology.py')],
        after=['formal.p1.load', 'formal.p4.jsonld', 'p3.load'], service='neo4j')
    add('p5.parse', after=['formal.p0.inputs'])
    add('p5.jsonld', after=['formal.p5.parse'])
    add('p5.load', after=['formal.p5.jsonld'], service='neo4j')
    add('p6.parse', after=['formal.p1.load', 'formal.p0.inputs'], service='neo4j')
    add('p6.metadata', after=['formal.p6.parse'], service='neo4j')
    add('p6.vectors', argv=[str(FORMAL / 'phase-6/qdrant/02_load_qdrant.py'), '--wg', 'RAN1'],
        after=['formal.p6.metadata'], service='qdrant', gpu=True)
    add('p6.search', after=['formal.p6.vectors'], service='neo4j,qdrant', gpu=True)
    add('p8.parse', after=['formal.p4.parse'])
    add('p8.vectors', argv=[str(FORMAL / 'phase-8/qdrant/01_load_qdrant.py')],
        after=['formal.p8.parse'], service='qdrant', gpu=True)
    add('p8.search-cache', after=['formal.p8.parse'])
    add('p8.search', after=['formal.p8.vectors', 'formal.p8.search-cache', 'formal.p4.load'],
        service='neo4j,qdrant', gpu=True)
    add('p9.parse', after=['formal.p5.parse'])
    add('p9.vectors', argv=[str(FORMAL / 'phase-9/qdrant/01_load_qdrant.py')],
        after=['formal.p9.parse'], service='qdrant', gpu=True)
    add('p9.search', after=['formal.p9.vectors', 'formal.p5.load'], service='neo4j,qdrant', gpu=True)
    add('p9.releases.parse', after=['formal.p9.parse'])
    add('p9.releases.load', argv=[str(FORMAL / 'phase-9/qdrant/02_load_release_points.py'), '--skip-snapshot'],
        after=['formal.p9.vectors', 'formal.p9.releases.parse'], service='qdrant', gpu=True)
    add('p9.releases.check', after=['formal.p9.releases.load'], service='qdrant')
    return steps


def load_module(root, path, name):
    location = safe(root, str(path))
    sys.path.insert(0, str(location.parent))
    spec = importlib.util.spec_from_file_location(name, location)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def run_cli(root, path, *arguments):
    result = subprocess.run([sys.executable, '-B', str(path), *arguments], cwd=root, timeout=900)
    require(result.returncode == 0, 'original formal CLI failed: ' + str(path))
    return {'script': str(path), 'exit': result.returncode}


def record(root, path):
    return {'path': path.relative_to(root).as_posix(), 'bytes': path.stat().st_size,
            'sha256': digest(path)}


def copy_input(source, destination):
    if destination.exists():
        require(destination.is_file() and not destination.is_symlink() and
                digest(source) == digest(destination), 'existing formal input differs')
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def verify_archive(path):
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        require(len(infos) <= 64 and sum(i.file_size for i in infos) <= MAX_EXPANDED_BYTES,
                'formal sample archive exceeds the expanded bound')
        names = set()
        for info in infos:
            relative(info.filename)
            require(info.filename not in names and not stat.S_ISLNK(info.external_attr >> 16),
                    'formal sample archive has duplicate/symlink members')
            names.add(info.filename)
        require(archive.testzip() is None, 'formal sample ZIP CRC failed')


def fetch(root, row):
    """Receive a pinned file with bounded retries, or verify an existing source."""
    from common.collection_sources import download_verified, verify_file

    target = safe(root, row['source_path'])
    if target.exists():
        require(verify_file(target, row), 'existing formal source bytes differ')
        return target, False
    import requests

    try:
        download_verified(requests, row['url'], target, row, timeout=(15, 90), attempts=3)
    except ValueError as error:
        raise ValueError(f'공식 자료 다운로드 실패 ({target.name}) — {error}') from None
    return target, True


def prepare_inputs(root, data):
    meeting_extractor = load_module(root, FORMAL / 'phase-0/extract/extract_meetings.py', 'smoke_meeting_extract')
    cr_extractor = load_module(root, FORMAL / 'phase-0/change-requests/06_extract_change_requests.py', 'smoke_cr_extract')
    converter = load_module(root, FORMAL / 'phase-0/transform/01_transform_doc_to_docx.py', 'smoke_formal_convert')
    receipt = {'inputs': [], 'body_tdocs': 0, 'meeting_lists': 1, 'conversions': []}
    base = root / 'ontology/input/tsg/RAN/formal'
    lists = []
    explicit_list = None
    for row in data['inputs']:
        path, received = fetch(root, row)
        if path.suffix == '.zip':
            verify_archive(path)
        kind = row['kind']
        if kind == 'meeting_list':
            lists.append(path)
            explicit_list = path
        elif kind in {'report', 'tdoc'}:
            status = meeting_extractor.extract_zip_recursive(path)
            require(status[0] in {'success', 'skipped'}, 'original meeting extraction failed')
            derived = meeting_extractor.EXTRACT_DIR / path.relative_to(meeting_extractor.SOURCE_DIR).with_suffix('')
            document = safe(root, str((derived / row['docx_member']).relative_to(root)))
            require(document.is_file(), 'selected original meeting DOCX is missing')
            if kind == 'report':
                copy_input(document, base / 'meetings/RAN1/Final_Report/Final_Report_RAN1-115.docx')
                lists.extend(sorted(derived.rglob('TDoc_List*.xlsx')))
            else:
                receipt['body_tdocs'] += 1
        elif kind == 'cr':
            statuses = cr_extractor.extract_zip_recursive(path)
            require(statuses and all(s in {'success', 'skipped'} for s, _ in statuses),
                    'original CR extraction failed')
            derived = cr_extractor.EXTRACT_DIR / path.relative_to(cr_extractor.SOURCE_DIR).with_suffix('')
            for original in sorted(derived.rglob('*.doc')):
                outcome = converter.convert_doc_to_docx(original, original.with_suffix('.docx'))
                require(outcome.get('success') is True,
                        'original CR DOC conversion failed: ' + str(outcome.get('error', 'no output')))
                receipt['conversions'].append(record(root, original.with_suffix('.docx')))
        else:
            with zipfile.ZipFile(path) as archive:
                member = archive.getinfo(row['docx_member'])
                target = path.parent / member.filename
                if target.exists():
                    require(target.read_bytes() == archive.read(member), 'existing TR DOCX differs')
                else:
                    target.write_bytes(archive.read(member))
            copy_input(target, base / 'TR/RAN1/38.867' / target.name)
            # One official release, byte-identical to the input body. This tests
            # payload grouping, not differences between two historical releases.
            copy_input(target, target.parent / 'Rel-18' / target.name)
        receipt['inputs'].append({**record(root, path), 'kind': kind, 'url': row['url'],
                                  'network_downloaded': received})
    # Phase-10 runs first in the integrated plan and may select the report's
    # final worksheet. Preserve that original selection and verify its bytes
    # against the pinned official sources instead of replacing it with a draft.
    target = safe(root, 'ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/TDoc_List_TSGR1_115.xlsx')
    if target.exists():
        matches = [source for source in lists if digest(source) == digest(target)]
        require(target.is_file() and not target.is_symlink() and matches,
                'promoted meeting list differs from every pinned official worksheet')
        selected = matches[0]
        promotion = 'preserved existing production Phase-10 selection'
    else:
        selected = explicit_list
        copy_input(selected, target)
        promotion = 'standalone adapter promotes the explicitly pinned meeting list'
    receipt['promoted_meeting_list'] = {**record(root, target),
                                        'source': selected.relative_to(root).as_posix(),
                                        'selection': promotion}
    return receipt


def jsonld_summary(root, phase):
    folder = root / f'ontology/output/tsg/RAN/formal/instances/phase-{phase}/RAN1'
    results = []
    for path in sorted(folder.glob('*.jsonld')):
        doc = json.loads(path.read_bytes()); graph = doc.get('@graph')
        require(isinstance(graph, list), 'formal JSON-LD @graph is missing')
        ids = [node.get('@id') for node in graph]
        require(all(isinstance(v, str) and v for v in ids) and len(ids) == len(set(ids)),
                'formal JSON-LD identity is absent or duplicated')
        results.append({**record(root, path), 'nodes': len(graph)})
    require(results and sum(row['nodes'] for row in results) > 0, 'formal JSON-LD output is empty')
    return {'artifacts': results, 'full_corpus_CQ_executed': False}


def parse_report(root):
    parser = load_module(root, FORMAL / 'phase-2/report-parser/report_parser.py', 'smoke_formal_report')
    source = root / 'ontology/input/tsg/RAN/formal/meetings/RAN1/Final_Report/Final_Report_RAN1-115.docx'
    folder = root / 'ontology/output/tsg/RAN/formal/parsed_reports/RAN1'
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / 'RAN1_115.json'
    report = parser.parse_report(source, meeting_id='RAN1#115',
                                 output_base=root / 'ontology/output/tsg/RAN/formal', output_path=target)
    value = report.to_dict()
    populations = {key: len(value.get(key, [])) for key in
                   ('agreements', 'conclusions', 'working_assumptions', 'fl_summaries', 'moderator_summaries', 'session_notes')}
    require(sum(populations.values()) > 0, 'original meeting report parser found no resolution/role evidence')
    return {'original_parser': 'report_parser.parse_report', 'populations': populations,
            'artifact': record(root, target)}


def tr_jsonld(root):
    """Generate the downloaded TR's metadata without inventing impact decisions."""
    generator = load_module(root, FORMAL / 'phase-5/tr-parser/02_generate_tr_jsonld.py', 'smoke_formal_tr_jsonld')
    reports = generator.load_tr_metadata()
    require(len(reports) == 1 and reports[0]['trNumber'] == '38.867', 'selected TR metadata identity differs')
    instance = generator.create_technical_report_instance(reports[0], [])
    output = generator.OUTPUT_DIR / 'technical_reports.jsonld'
    output.parent.mkdir(parents=True, exist_ok=True)
    from ontology.jsonld_context import canonical_document
    from common.atomic_io import write_json_atomic
    write_json_atomic(output, canonical_document({'@context': generator.CONTEXT, '@graph': [instance]}, wg='RAN1'))
    return {'artifact': record(root, output), 'original_generator': 'create_technical_report_instance',
            'scope': 'TechnicalReport metadata only', 'impact_mapping_executed': False,
            'impact_mapping_next': 'prepare_tr_mappings.py --wg RAN1 --mode pack; approved-agent build and verify'}


def load_tr(root):
    """Use production TR/Release loaders for the explicitly generated metadata."""
    loader = load_module(root, FORMAL / 'phase-5/neo4j/01_load_tr_ontology.py', 'smoke_formal_tr_load')
    reports = loader.load_jsonld('technical_reports.jsonld')
    require(len(reports) == 1, 'formal metadata load requires exactly one parsed TR')
    from neo4j import GraphDatabase
    with GraphDatabase.driver(loader.NEO4J_URI, auth=(loader.NEO4J_USER, loader.NEO4J_PASSWORD)) as driver:
        with driver.session() as session, session.begin_transaction() as tx:
            count = loader.load_tr_nodes(tx, reports)
            releases = loader.create_release_nodes(tx, reports)
            relations = loader.create_tr_release_relations(tx, reports)
            tx.commit()
        with driver.session() as session:
            actual = session.run('MATCH (t:TechnicalReport {trNumber:$number}) RETURN count(t) AS n',
                                 number='38.867').single()['n']
    require(count == actual == 1 and relations == 1, 'original TR metadata loader/readback differs')
    return {'TechnicalReport_nodes': actual, 'Release_nodes': releases, 'release_relations': relations,
            'impact_mapping_executed': False, 'manual_cypher_write': False}


def parse_tdocs(root, data):
    parser = load_module(root, FORMAL / 'phase-6/tdoc-parser/parse_tdoc_lib.py', 'smoke_formal_tdoc')
    resolver = parser.MetadataResolver(wg='RAN1')
    resolver.connect()
    require(resolver._connected, 'formal TDoc parsing requires the actual loaded Phase-1 graph')
    outputs = []
    try:
        for row in data['inputs']:
            if row['kind'] != 'tdoc':
                continue
            source = safe(root, row['source_path'])
            folder = root / 'data/corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_115/Docs' / source.stem
            paths = parser.tdoc_documents(folder)
            require(paths, 'selected TDoc has no original DOCX input')
            content = parser.parse_documents(paths, row['tdoc_number'])
            chunks = parser.ChunkEngine().chunk_sections(content.sections, tdoc_number=row['tdoc_number'])
            require(chunks and any(c.get('content', '').strip() for c in chunks), 'original TDoc parser produced no body chunks')
            metadata = resolver.resolve_metadata(row['tdoc_number'], data['meeting_id'])
            require(metadata.get('title') and metadata.get('source'), 'actual Phase-1 TDoc title/source missing')
            target = parser.OutputGenerator(root / 'vectordb/parsed/tdocs/RAN1').generate(
                content, chunks, metadata, data['meeting_id'])
            saved = json.loads((target / 'chunks.json').read_bytes())
            require(saved['tdocNumber'] == row['tdoc_number'] and saved['chunks'], 'saved TDoc body identity differs')
            outputs.append({'tdocNumber': row['tdoc_number'], 'chunks': len(saved['chunks']),
                            'metadata': metadata, 'artifact': record(root, target / 'chunks.json')})
    finally:
        resolver.close()
    return {'original_parser': 'parse_documents/ChunkEngine/OutputGenerator', 'documents': outputs,
            'tokenizer': 'original local BAAI/bge-m3 hard-limit validation'}


def enrich_tdocs(root, data):
    module = load_module(root, FORMAL / 'phase-6/metadata/01_enrich_metadata.py', 'smoke_formal_metadata')
    from neo4j import GraphDatabase
    with GraphDatabase.driver(module.axis.bolt_uri('RAN1'), auth=module.NEO4J_AUTH) as driver:
        metadata = module.fetch_all_metadata(driver, 'R1-')
    numbers = {r['tdoc_number'] for r in data['inputs'] if r['kind'] == 'tdoc'}
    require(numbers <= metadata.keys(), 'selected TDoc is absent from the actual Phase-1 KG')
    stats = module.update_chunks_files(module.get_parsed_base('RAN1'), metadata)
    require(stats['total'] == len(numbers) and not stats['errors'] and not stats['not_found'],
            'original TDoc metadata enrichment did not cover the selected inputs')
    return {'original_metadata_enrichment': True, 'stats': stats}


def chunk_receipt(root, phase):
    if phase == 6:
        paths = sorted((root / 'vectordb/parsed/tdocs/RAN1').glob('*/*/chunks.json'))
        require(1 <= len(paths) <= 2, 'formal TDoc parsed document count differs')
        documents = [json.loads(path.read_bytes()) for path in paths]
        require(all(isinstance(doc, dict) and doc.get('tdocNumber') == path.parent.name and
                    isinstance(doc.get('chunks'), list) for path, doc in zip(paths, documents)),
                'formal TDoc file/record identity differs')
        chunks = [chunk for doc in documents for chunk in doc['chunks']]
        identities = sorted({doc['tdocNumber'] for doc in documents})
    else:
        paths = [root / ('vectordb/parsed/cr/RAN1/ran1_cr_chunks.json' if phase == 8
                         else 'vectordb/parsed/tr/RAN1/38.867/chunks.json')]
        document = json.loads(paths[0].read_bytes())
        chunks = document if isinstance(document, list) else document.get('chunks')
        key = 'tdocNumber' if phase == 8 else 'trNumber'
        require(isinstance(chunks, list) and all(isinstance(c, dict) and
                isinstance(c.get(key), str) and c[key].strip() for c in chunks),
                'formal chunk identity is missing')
        identities = sorted({c[key] for c in chunks})
    text_key = 'content' if phase == 6 else 'text'
    require(isinstance(chunks, list) and chunks and
            all(isinstance(c, dict) and isinstance(c.get(text_key), str) and c[text_key].strip()
                for c in chunks), 'original formal chunk parser returned empty/invalid bodies')
    require(identities and (phase != 9 or identities == ['38.867']), 'formal chunk identity differs')
    return {'artifacts': [record(root, path) for path in paths], 'chunks': len(chunks), 'documents': identities,
            'full_corpus_CQ_executed': False}


def cr_search_cache_config(root):
    """Bind retrieval to the explicit, bounded builder's measured generation."""
    state = safe(root, CR_CACHE_STATE.as_posix())
    manifest = safe(root, (CR_CACHE_STATE / 'source_manifest.json').as_posix())
    receipt_path = safe(root, (CR_CACHE_STATE / 'build_receipt.json').as_posix())
    receipt = json.loads(receipt_path.read_bytes())
    source = safe(root, 'vectordb/parsed/cr/RAN1/ran1_cr_chunks.json')
    builder = safe(root, CR_CACHE_BUILDER.as_posix())
    cache = Path(receipt.get('cachePath', ''))
    require(cache.is_absolute() and cache.is_relative_to(state) and
            safe(root, cache.relative_to(root).as_posix()).is_file(),
            'formal CR search cache is outside its private work state')
    require(receipt.get('status') == 'ready' and receipt.get('collection') == 'ran1_cr_chunks' and
            receipt.get('source') == str(source) and receipt.get('sourceSha256') == digest(source) and
            receipt.get('codeSha256') == digest(builder) and
            receipt.get('sourceManifest') == str(manifest) and
            receipt.get('sourceManifestSha256') == digest(manifest) and
            receipt.get('cacheSha256') == digest(cache),
            'formal CR search cache/manifest differs from its measured generation')
    return {'search_cache_root': state, 'search_manifest_path': manifest,
            'search_manifest_sha256': receipt['sourceManifestSha256']}


def prepare_cr_search_cache(root):
    """Use the original explicit local-small cache CLI on the selected CRs."""
    parsed = chunk_receipt(root, 8)
    source = safe(root, 'vectordb/parsed/cr/RAN1/ran1_cr_chunks.json')
    builder = safe(root, CR_CACHE_BUILDER.as_posix())
    state = safe(root, CR_CACHE_STATE.as_posix())
    command = run_cli(root, CR_CACHE_BUILDER, '--collection', 'ran1_cr_chunks',
                      '--source', str(source), '--source-sha256', digest(source),
                      '--expected-code-sha256', digest(builder), '--cache-root', str(state),
                      '--build-mode', 'local-small',
                      '--write-source-manifest', str(state / 'source_manifest.json'),
                      '--receipt', str(state / 'build_receipt.json'))
    config = cr_search_cache_config(root)
    receipt = json.loads((state / 'build_receipt.json').read_bytes())
    require(receipt.get('chunks') == parsed['chunks'] and
            receipt.get('tdocs') == len(parsed['documents']),
            'actual CR search cache population differs from selected parsed inputs')
    return {'command': command, 'chunks': receipt['chunks'], 'documents': parsed['documents'],
            'manifest': record(root, config['search_manifest_path']),
            'receipt': record(root, state / 'build_receipt.json'),
            'cache': record(root, Path(receipt['cachePath'])),
            'builder_mode': 'local-small', 'full_corpus_CQ_executed': False}


def search_and_join(root, phase):
    """Exercise original retrieval and actual KG identity joins, separate from CQ."""
    script = '04_validate_search.py' if phase == 6 else '01_validate_search.py'
    module = load_module(root, FORMAL / f'phase-{phase}/validation' / script,
                         f'smoke_formal_search_{phase}')
    receipt = chunk_receipt(root, phase)
    collection = {6: 'ran1_tdoc_chunks', 8: 'ran1_cr_chunks', 9: 'ran1_tr_sections'}[phase]
    # The bounded check measures query -> real collection -> real graph wiring.
    # The original full-corpus CQ/reranking evaluation retains its own settings.
    settings = {} if phase == 6 else {'use_rerank': False}
    if phase == 8:
        settings.update(cr_search_cache_config(root))
    client = module.SearchClient(module.Config(**settings))
    key, label = {6: ('tdocNumber', 'Tdoc'), 8: ('tdocNumber', 'CR'), 9: ('trNumber', 'TechnicalReport')}[phase]
    query = ('sidelink positioning reference signal maintenance' if phase in {6, 8}
             else 'NR network controlled repeaters')
    try:
        count = client.qdrant.count(collection, exact=True).count
        require(count == receipt['chunks'], 'actual vector count differs from bounded parsed input')
        hits = client.search(query, top_k=3)
    finally:
        client.qdrant.close()
    require(hits and all(h.get(key) in receipt['documents'] for h in hits),
            'original formal search returned no in-scope identity')
    from neo4j import GraphDatabase
    from common import axis, credentials
    with GraphDatabase.driver(axis.bolt_uri('RAN1'), auth=credentials.neo4j_auth()) as driver:
        with driver.session() as session:
            expected_ids = sorted({h[key] for h in hits})
            rows = list(session.run(
                f'UNWIND $ids AS id OPTIONAL MATCH (n:{label} {{{key}:id}}) '
                'RETURN id, count(n) AS nodes', ids=expected_ids))
    joined = sorted(row['id'] for row in rows)
    require(joined == expected_ids and all(row['nodes'] == 1 for row in rows),
            'actual formal search identity has no unique KG document')
    return {'collection': collection, 'points': count, 'query': query, 'hits': len(hits),
            'KG_joined': joined, 'original_search': True, 'full_corpus_CQ_executed': False}


def integration_contract(root, profile):
    """Select original emitted links; source identifiers determine every endpoint."""
    from common import axis

    data = validate_profile(profile)
    root = Path(root).resolve()
    sources, nodes, edges, pending = [], {}, {}, []

    def read(phase, filename=None):
        directory = axis.tree_path('ontology_instances', wg=data['wg'], phase=phase, root=root)
        paths = [directory / filename] if filename else sorted(directory.glob('*.jsonld'))
        require(paths, f'integration source Phase-{phase} JSON-LD is missing')
        result = []
        for path in paths:
            path = safe(root, path.relative_to(root).as_posix())
            require(path.is_file(), 'integration source JSON-LD is missing: ' + str(path.relative_to(root)))
            graph = json.loads(path.read_bytes()).get('@graph')
            require(isinstance(graph, list) and all(isinstance(row, dict) for row in graph),
                    'integration source has no JSON-LD graph')
            sources.append(record(root, path))
            result.extend((row, path.relative_to(root).as_posix()) for row in graph)
        return result

    def value(row, key, default=None):
        raw = row.get(key, row.get('tdoc:' + key, default))
        return raw.get('@id', raw.get('@value', default)) if isinstance(raw, dict) else raw

    def refs(row, key):
        raw = value(row, key, [])
        return [item.get('@id') if isinstance(item, dict) else item
                for item in (raw if isinstance(raw, list) else [raw]) if item]

    def node(label, identity, properties=None, nulls=()):
        require(identity and all(isinstance(item, str) and item for item in identity.values()),
                'integration source endpoint identity is empty')
        token = label + ':' + json.dumps(identity, sort_keys=True, separators=(',', ':'))
        expected = dict(token=token, label=label, identity=identity,
                        properties=properties or {}, nulls=list(nulls))
        require(token not in nodes or nodes[token] == expected,
                'integration source identities disagree: ' + token)
        nodes[token] = expected
        return token

    def edge(start, relation, end, path, field):
        token = start + '-' + relation + '->' + end
        edges[token] = dict(token=token, source=start, relation=relation, target=end,
                            provenance={'path': path, 'field': field})

    p1 = read(1)
    p2 = read(2)
    p3 = read(3, 'release-aware/spec_extensions.jsonld')
    p4 = read(4)
    p5 = read(5, 'technical_reports.jsonld')
    references = p1 + [(row, path) for row, path in p4 if value(row, 'specNumber')]

    def reference(identity, label):
        selected = [(row, path) for row, path in references if row.get('@id') == identity]
        require(len(selected) == 1, 'integration source endpoint is missing or ambiguous: ' + str(identity))
        row, _ = selected[0]
        kinds = row.get('@type', [])
        kinds = kinds if isinstance(kinds, list) else [kinds]
        require((label == 'Tdoc' and value(row, 'tdocNumber')) or
                any(kind.rsplit(':', 1)[-1] == label for kind in kinds),
                'integration source endpoint has the wrong class: ' + str(identity))
        key = {'Meeting': 'meetingNumber', 'Tdoc': 'tdocNumber', 'Spec': 'specNumber',
               'Release': 'releaseName'}.get(label, 'id')
        identifier = identity if key == 'id' else value(row, key)
        return node(label, {key: identifier}, {'id': identity},
                    nulls=['specRelease'] if label == 'Spec' else [])

    selected_tdocs = {row['tdoc_number'] for row in data['inputs'] if row['kind'] == 'tdoc'}
    ledger = {row.get('@id'): (row, path) for row, path in p1 if value(row, 'tdocNumber')}
    meeting_refs = set()
    for number in sorted(selected_tdocs):
        identity = 'tdoc:' + number
        require(identity in ledger, 'integration selected body TDoc is absent from the original metadata')
        row, path = ledger[identity]
        start = reference(identity, 'Tdoc')
        meetings = refs(row, 'presentedAt')
        require(len(meetings) == 1, 'integration body TDoc requires one source meeting')
        meeting = reference(meetings[0], 'Meeting')
        require(nodes[meeting]['identity']['meetingNumber'] == data['meeting_id'],
                'integration body TDoc belongs to another meeting')
        meeting_refs.update(meetings)
        edge(start, 'PRESENTED_AT', meeting, path, 'presentedAt')
        for field, relation, label in [('belongsTo', 'BELONGS_TO', 'AgendaItem'),
                                       ('submittedBy', 'SUBMITTED_BY', 'Company'),
                                       ('modifies', 'MODIFIES', 'Spec'),
                                       ('targetRelease', 'TARGET_RELEASE', 'Release')]:
            targets = refs(row, field)
            for target in targets:
                edge(start, relation, reference(target, label), path, field)
            if not targets and field in {'belongsTo', 'submittedBy', 'modifies'}:
                pending.append({'path': number + ' -> ' + label,
                                'reason': 'selected source metadata emits no ' + field + ' reference'})

    for row, path in p3:
        number, release = value(row, 'specNumber'), value(row, 'specRelease')
        require((number, release) == ('38.211', 'Rel-19'), 'integration TS source identity differs')
        start = node('Spec', {'specNumber': number, 'specRelease': release}, {'id': row.get('@id')})
        # TS cover references are loaded before the meeting workbook regenerates
        # Phase-1 files. Their identity remains grounded in this TS extension.
        hub = node('Spec', {'specNumber': number}, {'id': 'tdoc:spec/' + number.replace('.', '_')},
                   nulls=['specRelease'])
        target = node('Release', {'releaseName': release}, {'id': value(row, 'specInRelease')})
        edge(start, 'IN_RELEASE_OF', hub, path, 'specNumber')
        edge(start, 'SPEC_IN_RELEASE', target, path, 'specInRelease')
    require(len(p3) == 1, 'integration requires the one original TS release variant')

    resolutions = [(row, path) for row, path in p2
                   if value(row, 'resolutionId') and value(row, 'madeAt') in meeting_refs]
    require(resolutions, 'integration minutes contain no source Resolution for the selected meeting')
    resolutions.sort(key=lambda item: (not any('tdoc:' + number in refs(item[0], 'references')
                                               for number in selected_tdocs),
                                       not any(target in ledger for target in refs(item[0], 'references')),
                                       value(item[0], 'resolutionId')))
    row, path = resolutions[0]
    start = node('Resolution', {'resolutionId': value(row, 'resolutionId')})
    edge(start, 'MADE_AT', reference(value(row, 'madeAt'), 'Meeting'), path, 'madeAt')
    known = [target for target in refs(row, 'references') if target in ledger]
    for target in known[:1]:
        edge(start, 'REFERENCES', reference(target, 'Tdoc'), path, 'references')
    if not known:
        pending.append({'path': 'representative minutes Resolution -> Tdoc',
                        'reason': 'selected source decision has no reference in the loaded metadata workbook'})

    packs = {row.get('@id'): (row, path) for row, path in p4 if value(row, 'crPackId')}
    crs = [(row, path) for row, path in p4 if row.get('@type') == 'tdoc:CR']
    require(packs and crs, 'integration requires original CRPack and CR extension sources')
    affects = [('affectsCoreSpec', 'AFFECTS_CORE_SPEC'), ('affectsTestSpec', 'AFFECTS_TEST_SPEC'),
               ('affectsOMSpec', 'AFFECTS_OM_SPEC')]
    for row, path in crs:
        identity = row.get('@id', '')
        number = identity.removeprefix('tdoc:')
        # Phase-4 backfills CRs absent from the meeting list by tdocNumber only.
        start = node('CR', {'tdocNumber': number}, {'id': identity} if identity in ledger else {})
        owners = refs(row, 'belongsToCRPack') or [pid for pid, (pack, _) in packs.items()
                                                 if identity in refs(pack, 'hasCR')]
        require(len(owners) == 1 and owners[0] in packs, 'integration CR has no unique source pack')
        pack, pack_path = packs[owners[0]]
        end = node('CRPack', {'crPackId': value(pack, 'crPackId')})
        edge(start, 'BELONGS_TO_CR_PACK', end, path, 'belongsToCRPack/hasCR')
        edge(end, 'HAS_CR', start, pack_path, 'hasCR/belongsToCRPack')
        for field, relation in affects:
            for target in refs(row, field):
                edge(start, relation, reference(target, 'Spec'), path, field)
        if identity in ledger:
            original, original_path = ledger[identity]
            for target in refs(original, 'modifies'):
                edge(start, 'MODIFIES', reference(target, 'Spec'), original_path, 'modifies')
        if not any(refs(row, field) for field, _ in affects) and not (
                identity in ledger and refs(ledger[identity][0], 'modifies')):
            pending.append({'path': number + ' -> Spec',
                            'reason': 'original CR source emits no supported Spec reference'})

    require(len(p5) == 1 and value(p5[0][0], 'trNumber') == '38.867', 'integration TR source identity differs')
    row, path = p5[0]
    start = node('TechnicalReport', {'trNumber': value(row, 'trNumber')},
                 {'trVersion': value(row, 'trVersion')})
    target = value(row, 'targetRelease')
    require(isinstance(target, str) and target.startswith('tdoc:release/Rel_'),
            'integration TR has no original target Release')
    release = target.rsplit('/', 1)[-1].replace('_', '-')
    edge(start, 'TARGET_RELEASE', node('Release', {'releaseName': release}, {'id': target}), path, 'targetRelease')
    pending.append({'path': 'TechnicalReport -> TRImpact -> Spec/Section',
                    'reason': 'the smoke TR metadata path retains approved impact mapping as a separate step'})

    email = profile.get('email')
    if email:
        path = safe(root, 'data/corpus/tsg/RAN/email/RAN1/threads.jsonl')
        require(path.is_file() and path.stat().st_size <= 1048576, 'integration normalized email source is missing or unbounded')
        threads = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        wanted = {(row['archive_code'], row['msg_id']) for row in email['messages']}
        messages = [m for thread in threads for m in thread.get('messages', [])]
        require(len(threads) == 1 and len(messages) == len(wanted)
                and {(m.get('archive_code'), m.get('msg_id')) for m in messages} == wanted,
                'integration email source differs from the selected messages')
        sources.append(record(root, path))
        rows_module = load_module(root, Path('scripts/tsg/RAN/email/common/phase-1/email_kg_rows.py'),
                                  'smoke_integration_email_rows')
        for thread in threads:
            start = node('EmailThread', {'threadKey': thread.get('thread_key')})
            for message in thread['messages']:
                projected = rows_module.to_message(message, thread['thread_key'])
                msg = node('EmailMessage', {'id': projected['id']},
                           {'messageId': projected['messageId'], 'archiveCode': projected['archiveCode']})
                delegate = node('Delegate', {'delegateId': projected['delegateId']})
                edge(msg, 'IN_THREAD', start, path.relative_to(root).as_posix(), 'thread_key/messages')
                edge(msg, 'SENT_BY', delegate, path.relative_to(root).as_posix(), 'messages.sender_raw')
            available = {value(row, 'specNumber'): row.get('@id') for row, _ in references
                         if value(row, 'specNumber') and not value(row, 'specRelease')}
            targets = sorted(set(thread.get('spec_anchors') or []) & available.keys())
            for number in targets:
                edge(start, 'ANCHORS', reference(available[number], 'Spec'),
                     path.relative_to(root).as_posix(), 'spec_anchors (original E1 easy channel)')
            if not targets:
                pending.append({'path': 'selected EmailThread -> Spec',
                                'reason': 'normalized source has no explicit reference to a loaded Spec hub; Contact anchors use the original E1 receipt'})
    return {'nodes': list(nodes.values()), 'edges': list(edges.values()), 'sources': sources,
            'pending': pending, 'resolution_source_population': len(resolutions)}


def verify_integration(session, contract):
    """Read exact source-derived endpoint and relationship identities from Neo4j."""
    indexed = {row['token']: row for row in contract['nodes']}
    node_groups, edge_groups = {}, {}
    for row in contract['nodes']:
        node_groups.setdefault((row['label'], tuple(row['identity'])), []).append(row)

    def pattern(alias, row, parameter):
        require(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', row['label']) and
                all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', key) for key in row['identity']),
                'integration query identity is invalid')
        props = ', '.join(key + ': ' + parameter + '.identity.' + key for key in row['identity'])
        return f'({alias}:{row["label"]} {{{props}}})'

    counts = Counter()
    for (label, _), rows in node_groups.items():
        query = ('UNWIND $rows AS expected OPTIONAL MATCH ' + pattern('n', rows[0], 'expected') +
                 ' WHERE all(key IN expected.nulls WHERE n[key] IS NULL) '
                 'RETURN expected.token AS token, count(n) AS nodes, '
                 'sum(CASE WHEN n IS NOT NULL AND all(key IN keys(expected.properties) '
                 'WHERE n[key] = expected.properties[key]) THEN 1 ELSE 0 END) AS valid')
        actual = list(session.run(query, rows=rows))
        require(len(actual) == len(rows) and {row['token'] for row in actual} == {row['token'] for row in rows}
                and all(row['nodes'] == row['valid'] == 1 for row in actual),
                'integration source endpoint has no unique matching KG identity: ' + label)
        counts[label] += len(actual)
    for row in contract['edges']:
        start, end = indexed[row['source']], indexed[row['target']]
        require(re.fullmatch(r'[A-Z][A-Z0-9_]*', row['relation']), 'integration relationship is invalid')
        group = (start['label'], tuple(start['identity']), row['relation'], end['label'], tuple(end['identity']))
        edge_groups.setdefault(group, []).append({**row, 'start': start, 'end': end})
    relations = Counter()
    for (_, _, relation, _, _), rows in edge_groups.items():
        query = ('UNWIND $rows AS expected OPTIONAL MATCH ' + pattern('a', rows[0]['start'], 'expected.start') +
                 ' WHERE all(key IN expected.start.nulls WHERE a[key] IS NULL) OPTIONAL MATCH ' +
                 pattern('b', rows[0]['end'], 'expected.end') +
                 ' WHERE all(key IN expected.end.nulls WHERE b[key] IS NULL) '
                 f'OPTIONAL MATCH (a)-[link:{relation}]->(b) '
                 'RETURN expected.token AS token, count(link) AS relationships')
        actual = list(session.run(query, rows=rows))
        require(len(actual) == len(rows) and {row['token'] for row in actual} == {row['token'] for row in rows}
                and all(row['relationships'] == 1 for row in actual),
                'integration original relationship is missing or duplicated: ' + relation)
        relations[relation] += len(actual)
    paths = [{'from': {'label': indexed[row['source']]['label'], 'identity': indexed[row['source']]['identity']},
              'relation': row['relation'],
              'to': {'label': indexed[row['target']]['label'], 'identity': indexed[row['target']]['identity']},
              'provenance': row['provenance']} for row in contract['edges']]
    return {'nodes': dict(counts), 'relationships': dict(relations),
            'representative_paths': paths, 'resolution_source_population': contract['resolution_source_population']}


def integration(root, profile):
    """Measure the representative natural joins after all sample/update steps."""
    contract = integration_contract(root, profile)
    from neo4j import GraphDatabase
    from common import axis, credentials
    with GraphDatabase.driver(axis.bolt_uri('RAN1'), auth=credentials.neo4j_auth()) as driver:
        with driver.session(default_access_mode='READ') as session:
            checks = verify_integration(session, contract)
    return {'coverage': 'representative', 'checks': checks, 'sources': contract['sources'],
            'selected_inputs': validate_profile(profile)['inputs'], 'pending': contract['pending'],
            'graph_writes': 0, 'full_corpus_CQ_executed': False}


def release_receipt(root, *, check_points=False):
    path = root / 'vectordb/parsed/tr/RAN1/release-aware/release_groups.json'
    doc = json.loads(path.read_bytes())
    require(doc.get('wg') == 'RAN1' and set(doc.get('trs', {})) == {'38.867'} and
            doc['trs']['38.867']['releases'] == ['Rel-18'] and
            doc.get('latest_groups') and not doc.get('embed_groups') and
            not doc.get('stats', {}).get('parse_failures'), 'single-release grouping identity/body differs')
    receipt = {'artifact': record(root, path), 'releases': ['Rel-18'],
               'groups': len(doc['latest_groups']), 'cross_release_quality_evaluated': False}
    if check_points:
        from qdrant_client import QdrantClient
        expected = chunk_receipt(root, 9)['chunks']
        client = QdrantClient(host='localhost', port=6333)
        try:
            points, offset = client.scroll('ran1_tr_sections', limit=1000, with_payload=True, with_vectors=False)
        finally:
            client.close()
        require(offset is None and len(points) == expected and all(
            p.payload.get('trNumber') == '38.867' and p.payload.get('isLatest') is True and
            p.payload.get('specReleases') == ['Rel-18'] for p in points),
            'single-release actual vector payload readback differs')
        receipt['points_verified'] = len(points)
    return receipt


def run_step(name, root, profile):
    """Execute a named adapter after the integrating runner checks its identity."""
    data = validate_profile(profile)
    root = Path(root).resolve()
    marker = safe(root, '.smoke-work.json')
    require(marker.is_file() and json.loads(marker.read_bytes()).get('source_root') == str(root),
            'formal adapter requires the private smoke work identity')
    if name == 'formal.p0.inputs':
        return prepare_inputs(root, data)
    if name == 'formal.p1.jsonld':
        commands = [run_cli(root, FORMAL / 'phase-1/jsonld' / script) for script in
                    ('01_company_normalization.py', '02_reference_classes.py', '03_tdoc_instances.py')]
        result = jsonld_summary(root, 1)
        ledger = json.loads((root / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/tdocs.jsonld').read_bytes())['@graph']
        ids = {row['@id'] for row in ledger}
        require(all('tdoc:' + row['tdoc_number'] in ids for row in data['inputs'] if row['kind'] == 'tdoc'),
                'selected body TDoc is missing from the actual Phase-1 list parser output')
        return {**result, 'commands': commands, 'meeting_list_scope': 'one complete official metadata workbook',
                'body_download_count': sum(row['kind'] == 'tdoc' for row in data['inputs'])}
    if name == 'formal.p2.parse':
        return parse_report(root)
    if name == 'formal.p2.jsonld':
        command = run_cli(root, FORMAL / 'phase-2/ontology/01_generate_jsonld.py')
        return {**jsonld_summary(root, 2), 'command': command}
    if name == 'formal.p4.parse':
        commands = [run_cli(root, FORMAL / 'phase-4/cr-parser' / script) for script in
                    ('01_parse_cover_sheets.py', '02_parse_cr_documents.py')]
        path = root / 'ontology/output/tsg/RAN/formal/parsed_cr/RAN1/cr_documents.json'
        rows = json.loads(path.read_bytes())['cr_documents']
        require(rows and all(not row.get('errors') for row in rows), 'selected CR document parsing failed')
        return {'commands': commands, 'documents': len(rows), 'artifact': record(root, path)}
    if name == 'formal.p4.jsonld':
        commands = [run_cli(root, FORMAL / 'phase-4/cr-parser' / script) for script in
                    ('03_generate_cr_jsonld.py', '04_validate_cr_jsonld.py')]
        return {**jsonld_summary(root, 4), 'commands': commands}
    if name == 'formal.p5.parse':
        command = run_cli(root, FORMAL / 'phase-5/tr-parser/01_parse_tr_docs.py')
        path = root / 'ontology/output/tsg/RAN/formal/parsed_tr/RAN1/tr_metadata.json'
        rows = json.loads(path.read_bytes())['technicalReports']
        require(len(rows) == 1 and rows[0]['trNumber'] == '38.867' and rows[0]['scope'] and
                rows[0]['trTitle'] and rows[0]['trVersion'] == '18.0.0', 'actual selected TR identity/content differs')
        return {'command': command, 'artifact': record(root, path), 'reports': 1}
    if name == 'formal.p5.jsonld':
        return tr_jsonld(root)
    if name == 'formal.p5.load':
        return load_tr(root)
    if name == 'formal.p6.parse':
        return parse_tdocs(root, data)
    if name == 'formal.p6.metadata':
        return enrich_tdocs(root, data)
    if name in {'formal.p8.parse', 'formal.p9.parse'}:
        phase = 8 if name == 'formal.p8.parse' else 9
        script = 'cr-parser/01_parse_cr_chunks.py' if phase == 8 else 'tr-parser/01_parse_tr_chunks.py'
        command = run_cli(root, FORMAL / f'phase-{phase}' / script)
        return {**chunk_receipt(root, phase), 'command': command}
    if name == 'formal.p8.search-cache':
        return prepare_cr_search_cache(root)
    if name in {'formal.p6.search', 'formal.p8.search', 'formal.p9.search'}:
        return search_and_join(root, int(name.split('.')[1][1:]))
    if name == 'formal.integration':
        return integration(root, profile)
    if name == 'formal.p9.releases.parse':
        command = run_cli(root, FORMAL / 'phase-9/tr-parser/02_parse_release_chunks.py')
        return {**release_receipt(root), 'command': command}
    if name == 'formal.p9.releases.check':
        return release_receipt(root, check_points=True)
    raise ValueError('unknown formal smoke adapter: ' + name)
