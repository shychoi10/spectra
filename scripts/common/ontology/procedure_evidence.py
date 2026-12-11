#!/usr/bin/env python3
"""Source-unit assessments for individual protocol procedures.

Spec: docs/common/process/spectra_operations_rulebook.md §3–4.
Ontology: a Procedure denotes a source-grounded protocol action plan.
Cycle: reviewed edition-specific source chunks → assessment → entity extraction.
Usage: assess_source_units(payloads, wg); no model, network or database writes.
"""
from __future__ import annotations

import hashlib
import json
import argparse
from pathlib import Path
import re

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
MANIFEST = ROOT / 'ontology/config/procedure_source_assessments.json'
UNIT_KINDS = frozenset(('individual_protocol_procedure', 'procedure_collection',
    'principle_or_guidance', 'asn1_module', 'message_definition',
    'information_element_definition', 'timing_requirement', 'reference_mapping', 'reference_only', 'pending'))


def normalize_title(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip().casefold()


def unit_key(payload):
    return (str(payload.get('specNumber') or ''), str(payload.get('sectionNumber') or ''),
            normalize_title(payload.get('sectionTitle', payload.get('procedureName', ''))))


def text_sha(payload):
    return hashlib.sha256(str(payload.get('text') or '').encode()).hexdigest()


def load_assessments(manifest_path=None):
    """Read local reviews; a fresh PC starts with an explicit empty review set."""
    path = Path(manifest_path) if manifest_path is not None else MANIFEST
    if not path.exists():
        return {'version': 1, 'reviewStatus': 'awaiting_local_review', 'assessments': []}
    manifest = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(manifest, dict) or not isinstance(manifest.get('assessments'), list):
        raise ValueError('Procedure review input requires an assessments list')
    seen = set()
    for entry in manifest['assessments']:
        if not isinstance(entry, dict):
            raise ValueError('Procedure review entry must be an object')
        for field in ('wg', 'specNumber', 'sectionNumber', 'procedureName', 'unitKind'):
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise ValueError('Procedure review requires nonempty ' + field)
        key = (entry['wg'], *unit_key(entry))
        if key in seen:
            raise ValueError('Duplicate Procedure review source unit')
        seen.add(key)
        kind = entry['unitKind']
        if kind not in UNIT_KINDS:
            raise ValueError('Unknown source-unit kind: ' + kind)
        if kind == 'pending':
            continue
        expected_verdict = ('confirmed_procedure' if kind == 'individual_protocol_procedure'
                            else 'reclassify_source_unit')
        if entry.get('verdict') != expected_verdict:
            raise ValueError('Reviewed Procedure unit requires the matching verdict')
        for field in ('sourceQuote', 'reviewExplanation'):
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise ValueError('Reviewed Procedure unit requires nonempty ' + field)
        chunks = entry.get('sourceChunks')
        if not isinstance(chunks, list) or not chunks:
            raise ValueError('Reviewed Procedure unit requires sourceChunks')
        chunk_keys, releases = set(), set()
        for chunk in chunks:
            if not isinstance(chunk, dict) or not isinstance(chunk.get('chunkId'), str) or not chunk['chunkId'].strip():
                raise ValueError('Procedure source chunk requires a chunkId')
            if not isinstance(chunk.get('textSha256'), str) or not re.fullmatch(r'[0-9a-f]{64}', chunk['textSha256']):
                raise ValueError('Procedure source chunk requires a SHA-256')
            editions = chunk.get('specReleases')
            if (not isinstance(editions, list) or not editions or
                    not all(isinstance(r, str) and re.fullmatch(r'Rel-\d+', r) for r in editions) or
                    len(editions) != len(set(editions))):
                raise ValueError('Procedure source chunk requires distinct actual releases')
            chunk_key = (chunk['chunkId'], tuple(sorted(editions)))
            if chunk_key in chunk_keys:
                raise ValueError('Duplicate Procedure review source chunk')
            chunk_keys.add(chunk_key)
            releases.update(editions)
        if entry.get('sourceReleases') != sorted(releases):
            raise ValueError('Procedure sourceReleases must match the reviewed chunks')
        locator = entry.get('sourceQuoteLocator')
        if not isinstance(locator, dict) or locator.get('chunkId') not in {c['chunkId'] for c in chunks}:
            raise ValueError('Procedure quote locator must name a reviewed source chunk')
    return manifest


def has_local_reviews(wg, manifest_path=None):
    return any(e['wg'] == wg and e.get('unitKind') != 'pending'
               for e in load_assessments(manifest_path)['assessments'])


def assess_source_units(payloads, wg, manifest_path=None):
    """Return reviewed and pending source units without classifying by title words.

    Every reviewed chunk must still have its exact body, title and edition. A
    new/changed source unit remains a candidate until its semantic assessment is
    supplied. Existing source units of other kinds remain available as Sections.
    """
    manifest = load_assessments(manifest_path)
    entries = {unit_key(e): (i, e) for i, e in enumerate(manifest['assessments']) if e['wg'] == wg}
    groups = {}
    for payload in payloads:
        groups.setdefault(unit_key(payload), []).append(payload)
    for key, chunks in groups.items():
        index, entry = entries.get(key, (None, None))
        kind, reason = 'pending', 'No source-unit semantic assessment for this source title and clause.'
        if entry and entry['unitKind'] != 'pending':
            if entry['unitKind'] not in UNIT_KINDS:
                raise ValueError(f'Unknown source-unit kind: {entry["unitKind"]}')
            expected = {(str(c['chunkId']), c['textSha256'], tuple(sorted(c['specReleases'])))
                        for c in entry['sourceChunks']}
            observed = {(str(p.get('chunkId') or ''), text_sha(p),
                         tuple(sorted(p.get('specReleases') or [p.get('specRelease')] if p.get('specRelease') else p.get('specReleases') or [])))
                        for p in chunks}
            if expected == observed:
                quote = entry['sourceQuote']
                locator = entry['sourceQuoteLocator']['chunkId']
                if not any(p.get('chunkId') == locator and quote in str(p.get('text') or '') for p in chunks):
                    raise ValueError(f'Source-unit quote missing: {key}')
                kind, reason = entry['unitKind'], entry['reviewExplanation']
            else:
                reason = f'Reviewed source chunks changed: missing={len(expected-observed)}, unreviewed={len(observed-expected)}.'
        yield {'key': key, 'unitKind': kind, 'reviewExplanation': reason,
               'assessmentIndex': index, 'assessment': entry, 'chunks': chunks}


def draft_assessments(payloads, wg, releases=()):
    """Bind supplied local chunks to pending reviews without semantic promotion."""
    groups = {}
    for original in payloads:
        chunk = dict(original)
        actual_releases = chunk.get('specReleases') or ([chunk['specRelease']] if chunk.get('specRelease') else list(releases))
        if (not all(isinstance(chunk.get(k), str) and chunk[k].strip()
                    for k in ('chunkId', 'text', 'specNumber', 'sectionNumber', 'sectionTitle')) or
                not isinstance(actual_releases, (list, tuple)) or not actual_releases or
                not all(isinstance(r, str) and re.fullmatch(r'Rel-\d+', r) for r in actual_releases)):
            raise ValueError('Every local chunk needs identity, text, title, clause and actual source release(s)')
        chunk['specReleases'] = sorted(set(actual_releases))
        groups.setdefault(unit_key(chunk), []).append(chunk)
    entries = []
    for (spec, section, _), chunks in sorted(groups.items()):
        first = chunks[0]
        quote = next(line for line in str(first['text']).splitlines() if line.strip())
        entries.append({'wg': wg, 'specNumber': spec, 'sectionNumber': section,
            'procedureName': first['sectionTitle'], 'unitKind': 'pending', 'verdict': 'pending',
            'reviewMethod': '', 'reviewExplanation': 'Awaiting local source-unit semantic review.',
            'sourceQuote': quote, 'sourceQuoteLocator': {'chunkId': first['chunkId']},
            'sourceChunks': [{'chunkId': c['chunkId'], 'textSha256': text_sha(c),
                'specReleases': c['specReleases']} for c in chunks],
            'sourceReleases': sorted({r for c in chunks for r in c['specReleases']})})
    if not entries:
        raise ValueError('No local source chunks supplied for review')
    return {'version': 1, 'reviewStatus': 'awaiting_local_review', 'assessments': entries}


def main(argv=None):
    parser = argparse.ArgumentParser(description='Create pending Procedure reviews from this PC\'s fresh parsed chunks; review unitKind, verdict and explanation before loading.')
    parser.add_argument('--wg', required=True, choices=[f'RAN{i}' for i in range(1, 6)])
    parser.add_argument('--input', required=True, type=Path, help='Fresh local JSON list or an object with a chunks list.')
    parser.add_argument('--release', action='append', default=[], help='Actual release of these chunks when their payload omits specRelease/specReleases, e.g. Rel-19.')
    parser.add_argument('--output', required=True, type=Path, help='New local review draft; an existing file is preserved.')
    args = parser.parse_args(argv)
    document = json.loads(args.input.read_text(encoding='utf-8'))
    chunks = document.get('chunks') if isinstance(document, dict) else document
    if not isinstance(chunks, list):
        raise ValueError('Input must contain a local chunks list')
    manifest = draft_assessments(chunks, args.wg, args.release)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({'state': 'awaiting_local_review', 'units': len(manifest['assessments']),
                      'output': str(args.output), 'sourceVerifiedProcedures': 0}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
