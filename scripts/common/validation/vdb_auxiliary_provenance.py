#!/usr/bin/env python3
"""vdb_auxiliary_provenance.py — auxiliary source/FK audit and guarded metadata correction.

Spec: operations rulebook §3–4; auxiliary producers and entity_loader_common.
Ontology: source units, document editions and declared entity references are distinct.
Cycle: full scroll → regenerate without embeddings → source-unit/edition/FK join.
배경: auxiliary payloads must reproduce their current primary source units.
사용: vdb_audit.py --auxiliary-provenance --out <receipt> [--reconcile-references <journal>]
LLM 호출: 없음. Source replay uses local readers and tokenization only.
Only reference-excerpt classification metadata can be reconciled. Source text,
point identifiers and vectors remain byte-equivalent; a full preimage precedes writes.
"""
from __future__ import annotations
import argparse
import bisect
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path[:0] = [str(ROOT/'scripts/common/ontology'), str(ROOT/'scripts/tsg/RAN/formal/common/phase-7')]
import apply_p1_to_wg as asn
import p1_1b_extract_ie_descriptions as desc
import p1_1c_extract_capability_rows as cap
from entity_loader_common import RAN_CONFIGS, get_neo4j, get_qdrant
from common import axis
from common.atomic_io import write_json_atomic
from qdrant_client import models
from lxml import etree


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, value)


def scroll(q, collection):
    before = q.count(collection, exact=True).count
    points, offset, offsets = [], None, set()
    while True:
        page, offset = q.scroll(collection, limit=500, offset=offset, with_payload=True, with_vectors=False)
        points.extend(page)
        if offset is None:
            break
        if isinstance(offset, bool) or not isinstance(offset, (int, str)) or offset in offsets:
            raise ValueError(f'{collection}: invalid or repeated scroll offset')
        offsets.add(offset)
    after = q.count(collection, exact=True).count
    if len(points) != before or before != after:
        raise ValueError(f'{collection}: population changed during full scroll')
    if len({p.id for p in points}) != before:
        raise ValueError(f'{collection}: repeated scroll point IDs')
    return points


def source_release(files, spec, *, source_snapshots=None):
    """Read actual document/version headers, including the split-document cover."""
    versions, cover_versions = set(), set()
    paths = list(files)
    for parent in sorted({p.parent for p in files}):
        paths += [p for p in parent.glob('*.docx') if 'cover' in p.name.lower() and p not in paths]
    pattern = re.compile(r'3GPP\s+TS\s+'+re.escape(spec)+r'\s+V\s*(\d+)\s*\.\s*(\d+)\s*\.\s*(\d+)', re.I)
    for path in paths:
        raw = path.read_bytes() if source_snapshots is None else source_snapshots[path]
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for member in archive.namelist():
                if member == 'word/document.xml' or re.fullmatch(r'word/(?:header|footer)\d+\.xml', member):
                    root = etree.fromstring(archive.read(member), etree.XMLParser(huge_tree=True))
                    text = '\n'.join(desc.docx_text.final_text(p) for p in root.iter(desc._W_P))
                    versions.update('.'.join(m.groups()) for m in pattern.finditer(text))
                    if member == 'word/document.xml':
                        cover_versions.update('.'.join(m.groups()) for m in pattern.finditer(text[:4000]))
    # The cover identifies the document edition. Preserve differing running-header
    # strings as source observations (some source headers concatenate revisions).
    selected = cover_versions or versions
    if len(selected) != 1:
        raise ValueError(f'{spec}: primary cover versions not unique: {selected}')
    version = next(iter(selected))
    return 'Rel-'+version.split('.')[0], version, paths, sorted(versions)


def source_units(wg, spec, kind):
    files = desc.find_docx_parts(desc.spec_dir(wg, spec))
    if not files:
        raise ValueError(f'{wg}/{spec}: no primary source inputs')
    identity_files = list(files)
    for parent in sorted({p.parent for p in files}):
        identity_files.extend(p for p in sorted(parent.glob('*.docx'))
                              if 'cover' in p.name.lower() and p not in identity_files)
    snapshots = {p: p.read_bytes() for p in identity_files}
    release, version, identity_files, header_versions = source_release(files, spec, source_snapshots=snapshots)
    parts = []
    for path in files:
        text, heads = source_text_with_headings(path, kind, source_bytes=snapshots[path])
        declarations = {}
        if kind == 'asn1':
            for match in re.finditer(r'(?<![A-Za-z0-9-])([A-Z][A-Za-z0-9-]*)\s*::=', text):
                declarations.setdefault(match.group(1), match.start())
        parts.append((path, text, heads, declarations))
    if kind == 'asn1':
        chunks = asn.extract_asn1_from_docx(files, spec, source_snapshots=snapshots,
                                           collection_name=axis.qdrant_collection(wg, 'ts_asn1_chunks'))
    elif kind == 'capability':
        from capability_source_rows import ledger_path
        ledger = ledger_path(ROOT, wg, spec)
        snapshots[ledger] = ledger.read_bytes()
        chunks = cap.native_chunks(ROOT, wg, spec, manifest_bytes=snapshots[ledger],
                                   source_snapshots={p.resolve(): raw for p, raw in snapshots.items()})
        identity_files.append(ledger)
    else:
        texts, spans, base = [], [], 0
        for path in files:
            text, tables = desc.extract_docx_text_with_tables(path, source_bytes=snapshots[path])
            texts.append(text)
            spans.extend((a+base, b+base) for a, b in tables)
            base += len(text)+1
        chunks = desc.make_chunks(desc.extract_ie_descriptions('\n'.join(texts), spec, spans), spec)
    origins = {}
    for chunk in chunks:
        if kind == 'capability':
            origin = chunk['capability']['source']
            origins[chunk['chunkId']] = {'sourcePath': origin['sourcePath'],
                'sourceSHA256': origin['sourceSHA256'], 'sourceLocator': origin['locator'],
                'sourceVersion': origin['sourceVersion'], 'sourceRelease': origin['sourceRelease'],
                'sourceSectionNumber':chunk['sectionNumber']}
            continue
        for path, text, heads, declarations in parts:
            if kind == 'asn1':
                offset = declarations.get(chunk['asn1']['ieName'], -1)
            else:
                offset = text.find(chunk['text'])
            if offset < 0:
                continue
            idx = bisect.bisect_right([h[0] for h in heads], offset)-1
            origins[chunk['chunkId']] = {'sourcePath':str(path.relative_to(ROOT)), 'sourceParagraphLine':text[:offset].count('\n')+1,
                'sourceSectionNumber':heads[idx][1] if idx >= 0 else None}
            break
    inventory = [{'path':str(p.relative_to(ROOT)), 'sha256':sha(snapshots[p])} for p in identity_files]
    for path in identity_files:
        if path.read_bytes() != snapshots[path]:
            raise ValueError('auxiliary primary source changed during reconstruction')
    return chunks, origins, {'release':release, 'version':version, 'headerVersionStrings':header_versions, 'identityBasis':'primary document cover; running-header variants retained', 'files':inventory}


def source_text_with_headings(path, kind, *, source_bytes=None):
    """Locate generated text in the same paragraph projection as its producer.

    Description bodies include OMML through chunk_text. Their source offsets
    therefore use that projection too; the primary citation reader stays intact.
    Paragraph order and numbered-heading ownership retain the ASN.1 contract.
    """
    if kind != 'description':
        return asn.extract_docx_text_with_headings(path, source_bytes=source_bytes)
    with zipfile.ZipFile(path if source_bytes is None else io.BytesIO(source_bytes)) as archive:
        root = etree.fromstring(archive.read('word/document.xml'), etree.XMLParser(huge_tree=True))
    lines, headings, offset = [], [], 0
    for paragraph in root.iter(desc._W_P):
        line = re.sub(r'[ \t]+', ' ', desc.docx_text.chunk_text(paragraph))
        style = paragraph.find(f'./{{*}}pPr/{asn._W_PSTYLE}')
        if style is not None and style.get(asn._W_VAL, '').lower().startswith('heading'):
            match = asn._HEADING_NUMBER_RE.match(line.strip())
            if match:
                headings.append((offset, match.group(1) or match.group(2)))
        lines.append(line)
        offset += len(line) + 1
    return '\n'.join(lines), headings


def kind_of(name):
    return 'asn1' if name.endswith('asn1_chunks') else 'capability' if name.endswith('capabilities') else 'description'


def join_point(payload, kind, entities, section_ids, hub_counts, release, origin):
    spec = payload['specNumber']
    name = (payload.get('asn1') or {}).get('ieName') or (payload.get('capability') or {}).get('feature')
    found = entities.get((spec, name), [])
    errors = []
    if hub_counts[spec] != 1:
        errors.append('spec_hub_not_unique')
    number = origin.get('sourceSectionNumber')
    section = f'{spec}-{release}-{number}' if number else None
    if section and section not in section_ids:
        errors.append('actual_source_section_absent')
    if kind == 'asn1':
        if len(found) != 1:
            errors.append('required_rrc_entity_not_unique')
        for entity in found:
            primary = (payload.get('sourceFragment') or {}).get('primaryChunkId', payload['chunkId'])
            if entity['properties'].get('asn1ChunkId') != primary:
                errors.append('declared_asn1_chunk_fk_mismatch')
            if section not in entity['sections']:
                errors.append('rrc_source_section_edition_mismatch')
    return {'entityExactMatchCount':len(found), 'actualSourceSectionId':section, 'errors':errors}


def reconcile_references(q, corrections, journal_path):
    if journal_path.exists():
        raise ValueError('Use a new immutable preimage journal path')
    journal = {'schema':1, 'observedAtUtc':datetime.now(timezone.utc).isoformat(), 'writes':[]}
    for collection, point_id, fresh in corrections:
        before = q.retrieve(collection, ids=[point_id], with_payload=True, with_vectors=True)
        if len(before) != 1 or before[0].payload.get('text') != fresh['text']:
            raise ValueError('Reference correction source body/preimage changed')
        metadata = {k:fresh[k] for k in ('sectionTitle','asn1','sourceUnitKind','sourceHeader','referenceTargetSpec')}
        record = {'collection':collection, 'before':before[0].model_dump(mode='json'), 'metadata':metadata, 'applied':False}
        journal['writes'].append(record)
        save(journal_path, journal)
        guard = q.retrieve(collection, ids=[point_id], with_payload=True, with_vectors=True)
        if len(guard) != 1 or guard[0].model_dump(mode='json') != record['before']:
            raise ValueError('Point changed after durable full preimage')
        q.set_payload(collection, payload=metadata, points=[point_id], wait=True)
        after = q.retrieve(collection, ids=[point_id], with_payload=True, with_vectors=True)
        expected = dict(record['before'], payload=dict(record['before']['payload'], **metadata))
        if len(after) != 1 or after[0].model_dump(mode='json') != expected:
            raise ValueError('Reference reconciliation readback differs from the full preimage plus declared metadata')
        record.update(applied=True, afterSha256=sha(after[0].model_dump(mode='json')))
        save(journal_path, journal)
    if not corrections:
        save(journal_path, journal)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--reconcile-references', type=Path)
    args = parser.parse_args(argv)
    q = get_qdrant(RAN_CONFIGS['RAN2'])
    try:
        return audit_collections(q, args)
    finally:
        q.close()


def audit_collections(q, args):
    """Audit the selected auxiliary population with a caller-owned client."""
    names = sorted(c.name for c in q.get_collections().collections if c.name.startswith('ran') and (c.name.endswith('_asn1_chunks') or c.name.endswith('_capabilities') or c.name.endswith('_ie_descriptions')))
    result = {'schema':1, 'observedAtUtc':datetime.now(timezone.utc).isoformat(), 'scope':'all current auxiliary payloads; exact primary producer regeneration and declared KG FK joins; vectors unchanged, not rescored', 'collections':{}, 'sources':{}, 'errors':[], 'capabilityEntityQualifierJoins':[]}
    if not names:
        result['errors'].append(['collection_selection', 'no_auxiliary_collections'])
    corrections = []
    for collection in names:
        wg = collection.split('_')[0].upper()
        kind = kind_of(collection)
        points = scroll(q, collection)
        if not points:
            result['errors'].append([collection, 'empty_population'])
        with get_neo4j(RAN_CONFIGS[wg]) as driver, driver.session() as session:
            rows = session.run('MATCH(n) WHERE n:RRCParameter OR n:CapabilityItem OPTIONAL MATCH(n)-[:definedInSection]->(s:Section) RETURN elementId(n) AS elementId,labels(n) AS labels,properties(n) AS properties,collect(s.sectionId) AS sections').data()
            section_ids = {r['id'] for r in session.run('MATCH(s:Section) RETURN s.sectionId AS id')}
            hubs = Counter(r['spec'] for r in session.run('MATCH(s:Spec) WHERE s.specRelease IS NULL RETURN s.specNumber AS spec'))
        entities = defaultdict(list)
        for row in rows:
            key = 'ieName' if 'RRCParameter' in row['labels'] else 'capabilityItemName'
            entities[(row['properties'].get('specNumber'),row['properties'].get(key))].append(row)
        expected, origins, source_meta = {}, {}, {}
        for spec in sorted({p.payload['specNumber'] for p in points}):
            fresh, locators, metadata = source_units(wg, spec, kind)
            expected.update((p['chunkId'],p) for p in fresh)
            origins.update(locators)
            source_meta[spec] = metadata
            result['sources'][wg+':'+spec] = metadata
        records, counts = [], Counter()
        seen = Counter(p.payload.get('chunkId') for p in points)
        for point in points:
            payload = point.payload
            cid = payload['chunkId']
            fresh = expected.get(cid)
            origin = origins.get(cid, {})
            joined = join_point(payload, kind, entities, section_ids, hubs, source_meta[payload['specNumber']]['release'], origin)
            if seen[cid] != 1: joined['errors'].append('duplicate_chunk_id')
            if fresh is None: joined['errors'].append('not_reproduced_from_current_primary_source')
            elif fresh['text'] != payload.get('text'): joined['errors'].append('source_body_mismatch')
            if fresh and fresh.get('sourceFragment'):
                if any(payload.get(key) != fresh.get(key) for key in ('sourceFragment', 'sourceDefinition', 'sourceText')):
                    joined['errors'].append('source_fragment_provenance_mismatch')
            if not origin: joined['errors'].append('source_locator_unresolved')
            classification = fresh.get('sourceUnitKind') if fresh else None
            if classification == 'reference_excerpt' and payload.get('asn1',{}).get('ieKind') != 'SOURCE_REFERENCE':
                joined['errors'].append('reference_mislabeled_as_definition')
                corrections.append((collection, point.id, fresh))
            if not joined['entityExactMatchCount']:
                counts['no_exact_entity_name_expected_optional' if kind != 'asn1' else 'required_entity_absent'] += 1
            record = {'pointId':str(point.id),'chunkId':cid,'sourceBodySha256':sha(payload.get('text','').encode()),'sourceUnitKind':classification or kind, **origin, **joined}
            records.append(record)
            for error in joined['errors']: result['errors'].append([collection,cid,error])
        absent = sorted(set(expected)-set(seen))
        if kind == 'asn1':
            from common.asn1_fragments import assemble_definition
            fragments = defaultdict(list)
            for point in points:
                if point.payload.get('sourceFragment'):
                    fragments[point.payload['sourceFragment']['primaryChunkId']].append(point.payload)
            for primary, members in fragments.items():
                try:
                    assemble_definition(members)
                except (ValueError, KeyError) as error:
                    result['errors'].append([collection, primary, 'definition_assembly_failed:' + str(error)])
        result['errors'].extend([collection,cid,'producer_chunk_absent'] for cid in absent)
        result['collections'][collection] = {'fullPointCount':len(points),'freshProducerCount':len(expected),'optionalEntityMatches':dict(Counter(r['entityExactMatchCount'] for r in records)), 'counts':dict(counts),'points':records}
        if kind == 'capability':
            capabilities = [r for r in rows if 'CapabilityItem' in r['labels']]
            ids = sorted({r['properties'].get('qualifierChunkId') for r in capabilities if r['properties'].get('qualifierChunkId')})
            main = wg.lower()+'_ts_sections'
            mapped = defaultdict(list)
            for start in range(0,len(ids),100):
                filt = models.Filter(must=[models.FieldCondition(key='chunkId',match=models.MatchAny(any=ids[start:start+100])), models.FieldCondition(key='releaseAware',match=models.MatchValue(value=True))])
                # Current primary chunks omit releaseAware; explicitly exclude history.
                filt = models.Filter(must=[filt.must[0]], must_not=[filt.must[1]])
                page, offset = q.scroll(main, scroll_filter=filt, limit=1000, with_payload=True, with_vectors=False)
                if offset is not None: raise ValueError('Qualifier FK lookup page truncated')
                for p in page: mapped[p.payload['chunkId']].append(p)
            for row in capabilities:
                props = row['properties']; matches = mapped[props.get('qualifierChunkId')]
                record = {'wg':wg,'capabilityItemName':props.get('capabilityItemName'),'qualifierChunkId':props.get('qualifierChunkId'),'currentPrimaryMatchCount':len(matches),'specMatches':all(p.payload.get('specNumber') == props.get('specNumber') for p in matches)}
                result['capabilityEntityQualifierJoins'].append(record)
                if len(matches) != 1 or not record['specMatches']: result['errors'].append([wg,props.get('capabilityItemName'),'qualifier_chunk_fk_invalid'])
        print(collection,len(points),'points',sum(bool(r['errors']) for r in records),'affected',flush=True)
        save(args.out,result)
    result['totalFullPointCount'] = sum(c['fullPointCount'] for c in result['collections'].values())
    save(args.out,result)
    if args.reconcile_references:
        unexpected = [e for e in result['errors'] if e[-1] != 'reference_mislabeled_as_definition']
        if unexpected: raise ValueError(f'Additional audit errors require investigation: {unexpected[:5]}')
        reconcile_references(q,corrections,args.reconcile_references)
        result['referenceReconciliationJournal'] = str(args.reconcile_references)
        result['resolvedErrors'] = result['errors']
        result['errors'] = []
        corrected = {(collection,str(point_id)) for collection,point_id,_ in corrections}
        for collection, assessment in result['collections'].items():
            for record in assessment['points']:
                if (collection,record['pointId']) in corrected:
                    record['errors'] = []
                    record['classificationReadback'] = 'SOURCE_REFERENCE; source text and full vector equal durable preimage'
        result['readbackScope'] = 'Full population joins precede metadata correction; every corrected point is reread with full vector and immutable body checks.'
        save(args.out,result)
    return 1 if result['errors'] else 0

if __name__ == '__main__': raise SystemExit(main())
