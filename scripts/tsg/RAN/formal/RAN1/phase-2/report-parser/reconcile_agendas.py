#!/usr/bin/env python3
"""reconcile_agendas.py — Fence source-heading corrections while preserving event identities.

Spec: docs/tsg/RAN/formal/RAN1/phase-2/step1_parsing.md.
Ontology: functional belongsTo and Resolution resolutionBelongsTo.
Cycle: accepted DOCX headings -> existing parsed occurrences -> canonical Phase 2.
배경: repeated TOC titles and title topic coverage are different from primary placement.
사용: --out DIRECTORY [--apply]; dry run always records the complete proposal first.
LLM 호출: none. This CLI writes files only; live reconciliation is separate.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import sys
import importlib.util

from docx import Document
from agenda_matcher import AgendaMatcher, build_sections, child_parent_receipts
from toc_parser import _parse_toc_text
from role_extractor import TDOC_ID_PATTERN

ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
import docx_text
import agenda_number
import decision_marks
from meeting_slot import save_bytes_atomic

PARSED = ROOT / 'ontology/output/tsg/RAN/formal/parsed_reports/RAN1'
INSTANCES = ROOT / 'ontology/output/tsg/RAN/formal/instances/phase-2/RAN1'
PHASE1 = ROOT / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN1'
CATEGORIES = ('agreements', 'conclusions', 'working_assumptions')
ROLES = ('session_notes', 'fl_summaries', 'moderator_summaries')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def relative(path):
    return str(path.relative_to(ROOT))


def source_sections(path, *, include_toc=False):
    """Read accepted heading text in the parser's body-paragraph coordinate system."""
    doc = Document(path)
    paragraphs = docx_text.body_paragraphs(doc)
    styles = {s.style_id: (s.name or '').lower() for s in doc.styles}
    toc, headings = [], []
    for index, paragraph in enumerate(paragraphs):
        pr = paragraph._p.pPr
        sid = pr.pStyle.val if pr is not None and pr.pStyle is not None else None
        style = styles.get(sid, '')
        if not (style.startswith('toc ') or style.startswith('heading')):
            continue
        try:
            level = int(style.split()[-1])
        except (ValueError, IndexError):
            level = 1 if style.startswith('heading') else 0
        if not 1 <= level <= 5:
            continue
        text = docx_text.final_text(paragraph)
        if style.startswith('toc '):
            entry = _parse_toc_text(text, level, index)
            if entry:
                toc.append(entry)
        else:
            headings.append((index, level, text))
    sections = build_sections(headings, AgendaMatcher(toc), len(paragraphs))
    records = [dict(agenda_number=s.agenda_number, title=s.title,
                    heading_level=s.heading_level, start_index=s.start_index,
                    end_index=s.end_index) for s in sections]
    return (records, paragraphs, toc) if include_toc else (records, paragraphs)


def placement_receipts(sections, paragraphs, toc):
    """Qualify exact heading/TOC matches; retain approximate placements for review."""
    matcher = AgendaMatcher(toc)
    child_hints=child_parent_receipts([
        (s['start_index'],s['heading_level'],s['title']) for s in sections],matcher)
    stack, receipts = [], {}
    for section in sections:
        level = section['heading_level']
        stack = [s for s in stack if s['heading_level'] < level]
        parent = stack[-1]['agenda_number'] if stack else None
        number, title = section['agenda_number'], section['title']
        candidates = [e for e in toc if e.level == level
                      and matcher._normalize_title(e.title) == matcher._normalize_title(title)
                      and (not parent or parent == 'UNKNOWN' or e.agenda_number.startswith(parent + '.'))]
        exact = next((e for e in candidates if e.agenda_number == number), None)
        child_hint=child_hints.get(section['start_index'])
        if child_hint and child_hint['agenda']!=number:
            child_hint=None
        verified = (child_hint is not None and child_hint['agenda']==number) or agenda_number.own(title) == number or (
            exact is not None and len({e.agenda_number for e in candidates}) == 1)
        enclosing = next((receipts[s['start_index']] for s in reversed(stack)
                          if s['agenda_number'] == number
                          and receipts[s['start_index']]['evidenceStatus'] == 'source_verified'), None)
        evidence = [{'paragraphIndex': section['start_index'],
                     'quote': docx_text.final_text(paragraphs[section['start_index']]),
                     'role': 'source_heading'}]
        if exact:
            evidence.append({'paragraphIndex': exact.paragraph_index,
                             'quote': docx_text.final_text(paragraphs[exact.paragraph_index]),
                             'role': 'numbered_table_of_contents_entry'})
        if child_hint:
            for at,entries in child_hint['children']:
                evidence.append({'paragraphIndex':at,'quote':docx_text.final_text(paragraphs[at]),
                                 'role':'direct_child_heading_binding_parent'})
                for entry in entries:
                    evidence.append({'paragraphIndex':entry.paragraph_index,
                        'quote':docx_text.final_text(paragraphs[entry.paragraph_index]),
                        'role':'numbered_child_table_of_contents_entry'})
        for ancestor in stack:
            evidence.append({'paragraphIndex': ancestor['start_index'],
                             'quote': docx_text.final_text(paragraphs[ancestor['start_index']]),
                             'role': 'enclosing_heading'})
        if not verified and enclosing:
            # This asserts the numbered enclosing agenda only. The unnumbered
            # topic heading receives no invented child agenda identifier.
            evidence.extend(enclosing['evidence'])
        receipts[section['start_index']] = {
            'evidenceStatus': 'source_verified' if verified or enclosing else 'pending',
            'method': 'explicit_heading_number' if agenda_number.own(title) == number else
                      'exact_child_toc_common_parent_within_source_heading_boundary' if child_hint else
                      'exact_toc_title_level_parent_context' if verified else
                      'verified_enclosing_agenda_without_invented_subtopic_number' if enclosing else
                      'approximate_or_inherited_heading_requires_review',
            'agenda': number, 'evidence': evidence}
        stack.append(section)
    return receipts


def role_placement_records(report, sections, paragraphs, toc, source_sha):
    receipts = placement_receipts(sections, paragraphs, toc)
    meeting = report['meeting_id'].split('#', 1)[1]
    rows = []
    for category in ROLES:
        for role in report.get(category, []):
            at = role['paragraph_index']
            quote = docx_text.final_text(paragraphs[at])
            own = TDOC_ID_PATTERN.match(quote)
            if own is None or decision_marks.canonical_tdoc(own.group(1)) != role['tdoc_number']:
                raise ValueError(f'Role Tdoc identity is not its actual source paragraph: {role["tdoc_number"]}')
            near = next((s for s in reversed(sections) if s['start_index'] <= at), None)
            bound = deepcopy(receipts[near['start_index']]) if near else {
                'evidenceStatus': 'pending', 'method': 'source_heading_absent',
                'agenda': 'UNKNOWN', 'evidence': []}
            if role['agenda_item'] != bound['agenda']:
                raise ValueError(f'Stale parsed role source placement: {role["tdoc_number"]}')
            rows.append({'assertionId': f'RAN1:role-agenda:{meeting}:{role["tdoc_number"]}:p{at}',
                         'tdoc': 'tdoc:' + role['tdoc_number'], 'meeting': report['meeting_id'],
                         'category': category, 'paragraphIndex': at,
                         'sourcePath': report['docx_path'], 'sourceSha256': source_sha,
                         'agendaId': f'tdoc:agenda/{meeting.removesuffix("-e")}-{bound["agenda"]}',
                         **bound,
                         'evidence': [{'paragraphIndex': at, 'quote': quote,
                                       'role': 'source_role_document_entry'}, *bound['evidence']]})
    return rows


def repair_report(previous, sections):
    """Change placement fields only after proving that heading occurrences match."""
    result = deepcopy(previous)
    old = previous['sections']
    structural = ('title', 'heading_level', 'start_index', 'end_index')
    if len(old) != len(sections) or any(
            any(a.get(k) != b.get(k) for k in structural)
            for a, b in zip(old, sections)):
        raise ValueError(f'{previous["meeting_id"]}: accepted heading topology changed; review required')
    changes = []
    for index, (a, b) in enumerate(zip(old, sections)):
        if a['agenda_number'] != b['agenda_number']:
            result['sections'][index]['agenda_number'] = b['agenda_number']
            changes.append({'category': 'sections', 'index': index,
                            'paragraphIndex': a['start_index'], 'quote': a['title'],
                            'before': a['agenda_number'], 'after': b['agenda_number']})
    for category in (*CATEGORIES, *ROLES):
        for index, row in enumerate(previous.get(category, [])):
            at = row['paragraph_index']
            near = next((s for s in reversed(sections) if s['start_index'] <= at), None)
            agenda = near['agenda_number'] if near else 'UNKNOWN'
            if row['agenda_item'] != agenda:
                result[category][index]['agenda_item'] = agenda
                changes.append({'category': category, 'index': index,
                                'decisionId': row.get('decision_id'), 'tdocNumber': row.get('tdoc_number'),
                                'paragraphIndex': at, 'before': row['agenda_item'], 'after': agenda,
                                'sourceHeading': near})
    return result, changes


def plan_report(path):
    before = path.read_bytes()
    previous = json.loads(before)
    source = ROOT / previous['docx_path']
    source_before = source.read_bytes()
    sections, paragraphs, toc = source_sections(source, include_toc=True)
    receipts=placement_receipts(sections,paragraphs,toc)
    after, changes = repair_report(previous, sections)
    for change in changes:
        if change['category'] != 'sections':
            change['sourceParagraphQuote'] = docx_text.final_text(paragraphs[change['paragraphIndex']])
            at=change['sourceHeading']['start_index'] if change['sourceHeading'] else None
        else:
            at=change['paragraphIndex']
        change['placementAssessment']=receipts.get(at,{'evidenceStatus':'pending','method':'source_heading_absent'})
    if sha(source.read_bytes()) != sha(source_before):
        raise ValueError(f'Source changed while reading {source}')
    print(path.name, dict(Counter(c['category'] for c in changes)), flush=True)
    return {'path': relative(path), 'beforeSha256': sha(before),
            'source': {'path': relative(source), 'sha256': sha(source_before)},
            'changes': changes, 'after': after,
            'headingPlacementAssessments':receipts,
            'rolePlacementRecords': role_placement_records(after, sections, paragraphs, toc, sha(source_before))}


def canonical_projection(reports, registered):
    resolutions, roles = {}, {}
    for report in reports:
        meeting = report['meeting_id'].split('#', 1)[1].removesuffix('-e')
        for category in CATEGORIES:
            for row in report.get(category, []):
                resolutions[row['decision_id']] = f'tdoc:agenda/{meeting}-{row["agenda_item"]}'
        for category in ROLES:
            for row in report.get(category, []):
                key = 'tdoc:' + row['tdoc_number']
                if key not in registered:
                    raise ValueError(f'Phase-1 registration missing for {key}')
                roles[key] = registered[key]
    return resolutions, roles


def plan_artifact(path, mapping, key, field):
    raw = path.read_bytes()
    document = json.loads(raw)
    changes = []
    for index, row in enumerate(document['@graph']):
        identity = row[key]
        if identity not in mapping:
            raise ValueError(f'{path}: canonical record absent from parsed source {identity}')
        target = mapping[identity]
        if row.get(field) != target:
            changes.append({'index': index, 'identity': identity, 'field': field,
                            'before': row.get(field), 'after': target})
            row[field] = target
    return {'path': relative(path), 'beforeSha256': sha(raw), 'changes': changes, 'after': document}


def role_artifacts(reports, registered):
    path = Path(__file__).parent.parent / 'ontology/01_generate_jsonld.py'
    spec = importlib.util.spec_from_file_location('ran1_agenda_role_producer', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    placements = {row['assertionId']: row for report in reports for row in report['rolePlacementRecords']}
    source_reports = [r['after'] for r in reports]
    generated = [('summaries.jsonld', module.generate_summaries_jsonld(source_reports, registered, placements)),
                 ('session_notes.jsonld', module.generate_session_notes_jsonld(source_reports, registered, placements))]
    output = []
    for name, current in generated:
        path = INSTANCES / name
        raw = path.read_bytes(); previous = json.loads(raw)
        if len(previous['@graph']) != len(current['@graph']):
            raise ValueError('Role population changed during agenda-only projection')
        changes = []
        for index, (old, new) in enumerate(zip(previous['@graph'], current['@graph'])):
            if any(old.get(k) != new.get(k) for k in ('@id', 'title', 'meeting', 'summaryType')):
                raise ValueError(f'Role occurrence order/identity changed: {name} row {index}')
            for field in ('agenda', 'reportedUnderAgenda'):
                before, after = old.get(field), new.get(field)
                if before != after:
                    changes.append({'index': index, 'identity': old['@id'], 'field': field,
                                    'before': before, 'after': after})
                    if after is None:
                        old.pop(field, None)
                    else:
                        old[field] = after
        previous['@context']['reportedUnderAgenda'] = {'@id': 'https://w3id.org/spectra#reportedUnderAgenda', '@type': '@id'}
        output.append({'path': relative(path), 'beforeSha256': sha(raw), 'changes': changes, 'after': previous})
    from role_agenda_evidence import evidence_document
    from ontology.jsonld_context import canonical_document
    document = canonical_document(evidence_document(placements.values(), module.CONTEXT), wg='RAN1')
    path = INSTANCES / 'role_agenda_evidence.jsonld'
    old = path.read_bytes() if path.exists() else None
    output.append({'path': relative(path), 'beforeSha256': sha(path.read_bytes()) if path.exists() else None,
                   'changes': [] if old is not None and json.loads(old) == document else
                              [{'field': 'source_qualified_report_placements', 'count': len(placements)}],
                   'after': document})
    return output


def agenda_closure(reports, artifacts):
    """Use the same complete verified source-heading population as fresh builds.

    All promoted Tdoc-list editions of a canonical meeting contribute to its
    registered-agenda union. The ledger keeps one physical master locator per
    record and fences every selected physical source in sourceInputs.
    """
    from agenda_source_supplements import validated_records, _meeting, _source_meeting, _registered_agendas, _verified
    path = PHASE1 / 'agenda_items.jsonld'
    raw = path.read_bytes(); document = json.loads(raw)
    ids = {row['@id'] for row in document['@graph']}
    required = {row['resolutionBelongsTo'] for a in artifacts[:3] for row in a['after']['@graph']}
    required.update(row['reportedUnderAgenda'] for a in artifacts[3:5] for row in a['after']['@graph']
                    if 'reportedUnderAgenda' in row)
    selected={_meeting(r['after']['meeting_id']) for r in reports}
    source_inputs={r['source']['path']:r['source']['sha256'] for r in reports}
    masters = ROOT / 'ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List'
    groups={}
    for master in sorted(p for p in (masters.iterdir() if masters.exists() else [])
                         if p.is_file() and p.suffix.lower() in {'.xlsx','.xlsm'}):
        meeting=_source_meeting(master,'RAN1','TDoc_List')
        if meeting not in selected:
            continue
        master_sha=sha(master.read_bytes());sheet,registered=_registered_agendas(master)
        source_inputs[relative(master)]=master_sha
        groups.setdefault(meeting,[]).append((master,master_sha,sheet,registered))
    if set(groups)!=selected:
        raise ValueError('Selected report meeting has no registered-agenda master')
    by_id={}
    for report in reports:
        meeting=_meeting(report['after']['meeting_id'])
        registered=set().union(*(row[3] for row in groups[meeting]))
        master,master_sha,sheet,_=groups[meeting][0]
        for section in report['after']['sections']:
            number=section['agenda_number']
            receipt=report['headingPlacementAssessments'][section['start_index']]
            if number in registered or not _verified(receipt):
                continue
            identity=f'tdoc:agenda/{meeting}-{number}'
            record={'id':identity,'meetingId':f'RAN1#{meeting}','agendaNumber':number,
                    'agendaDescription':section['title'],'source':report['source'],
                    'evidence':receipt['evidence'],'tdocList':{
                        'path':relative(master),'sha256':master_sha,'sheet':sheet}}
            if identity in by_id and by_id[identity]['agendaDescription']!=section['title']:
                raise ValueError('Distinct source titles compete for one report agenda identity')
            by_id.setdefault(identity,record)
    if required-ids-set(by_id):
        raise ValueError('Required agenda endpoints lack verified source-heading closure')
    records=[by_id[identity] for identity in sorted(by_id)]
    ledger = ROOT / 'ontology/input/tsg/RAN/formal/meetings/RAN1/agenda_source_supplements.json'
    previous={'schemaVersion':'1.0.0','wg':'RAN1','selectedMeetings':sorted(selected),
              'sourceInputs':dict(sorted(source_inputs.items())),'records':records}
    validated = validated_records(ROOT, 'RAN1', document=previous)
    added=[]
    for record in records:
        if record['id'] in ids:
            continue
        added.append(record['id'])
        document['@graph'].append({'@id': record['id'], '@type': 'tdoc:AgendaItem',
                                  'tdoc:agendaNumber': record['agendaNumber'],
                                  'tdoc:meetingNumber': record['meetingId'].split('#')[1].removesuffix('-e'),
                                  'tdoc:agendaDescription': record['agendaDescription']})
    old_ledger=ledger.read_bytes() if ledger.exists() else None
    return [{'path': relative(ledger), 'beforeSha256': sha(ledger.read_bytes()) if ledger.exists() else None,
             'changes':[] if old_ledger is not None and json.loads(old_ledger)==previous else
                [{'field': 'source_bound_report_agenda_closure', 'count': len(records)}], 'after': previous},
            {'path': relative(path), 'beforeSha256': sha(raw),
             'changes':[] if not added else [{'field': 'source_bound_agenda_nodes', 'count': len(added)}], 'after': document}], validated


def atomic_bytes(path, data):
    save_bytes_atomic(path, data)


def apply_files(rows, inputs, out, *, root=ROOT):
    """Fence every input, persist full preimages, and restore only our exact writes."""
    selected = [r for r in rows if r['changes']]
    journal_path = out / 'file_journal.json'
    preimages = out / 'preimages'; preimages.mkdir(exist_ok=True)
    journal = {'status': 'preflight', 'records': [], 'requiresReview': []}

    def digest_at(path):
        return sha(path.read_bytes()) if path.exists() else None

    def check_inputs():
        for path, expected in inputs.items():
            if digest_at(root / path) != expected:
                raise ValueError(f'Input SHA fence changed: {path}')

    def checkpoint():
        atomic_bytes(journal_path, json.dumps(journal, ensure_ascii=False, indent=2).encode() + b'\n')

    check_inputs()
    for row in selected:
        path = root / row['path']
        if digest_at(path) != row['beforeSha256']:
            raise ValueError(f'Canonical SHA fence changed: {path}')
        if row['beforeSha256'] is not None:
            preimage = preimages / (row['beforeSha256'] + '.gz')
            if not preimage.exists():
                atomic_bytes(preimage, gzip.compress(path.read_bytes(), mtime=0))
            if sha(gzip.decompress(preimage.read_bytes())) != row['beforeSha256']:
                raise ValueError('Durable file preimage SHA mismatch')
        after = json.dumps(row['after'], ensure_ascii=False, indent=2).encode() + b'\n'
        journal['records'].append({'path': row['path'], 'beforeSha256': row['beforeSha256'],
                                   'afterSha256': sha(after), 'written': False})
    journal['status'] = 'preimages_persisted'; checkpoint()
    try:
        for row, receipt in zip(selected, journal['records']):
            check_inputs()
            path = root / row['path']
            if digest_at(path) != row['beforeSha256']:
                raise ValueError(f'Pre-write CAS changed: {path}')
            after = json.dumps(row['after'], ensure_ascii=False, indent=2).encode() + b'\n'
            receipt['attempted'] = True
            atomic_bytes(path, after)
            receipt['written'] = True; checkpoint()
            if digest_at(path) != receipt['afterSha256']:
                raise RuntimeError(f'Canonical readback mismatch: {path}')
        check_inputs()
        for receipt in journal['records']:
            if digest_at(root / receipt['path']) != receipt['afterSha256']:
                raise ValueError(f'Final file fence changed: {receipt["path"]}')
        journal['status'] = 'complete'; checkpoint()
    except BaseException:
        for receipt in reversed(journal['records']):
            if not receipt.get('attempted'):
                continue
            path = root / receipt['path']
            current = digest_at(path)
            if current == receipt['beforeSha256']:
                continue
            if current != receipt['afterSha256']:
                journal['requiresReview'].append(receipt['path'])
                continue
            if receipt['beforeSha256'] is None:
                path.unlink()
            else:
                atomic_bytes(path, gzip.decompress((preimages / (receipt['beforeSha256'] + '.gz')).read_bytes()))
            receipt['restored'] = True
        journal['status'] = 'failed_requires_review' if journal['requiresReview'] else 'failed_own_writes_restored'
        checkpoint()
        raise
    return journal


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    codes = [Path(__file__), Path(__file__).with_name('agenda_matcher.py'),
             Path(__file__).with_name('report_parser.py'),Path(__file__).with_name('models.py'),
             Path(__file__).with_name('role_extractor.py'), Path(__file__).with_name('toc_parser.py'),
             Path(__file__).parent.parent / 'ontology/01_generate_jsonld.py',
             ROOT / 'scripts/tsg/RAN/formal/common/role_agenda_evidence.py',
             ROOT / 'scripts/tsg/RAN/formal/common/agenda_source_supplements.py',
             ROOT / 'scripts/tsg/RAN/formal/common/docx_text.py',
             ROOT / 'scripts/tsg/RAN/formal/common/agenda_number.py',
             ROOT / 'scripts/tsg/RAN/formal/common/decision_marks.py',
             ROOT / 'scripts/tsg/RAN/formal/common/meeting_slot.py',
             ROOT / 'scripts/common/ontology/jsonld_context.py']
    code_fences = {relative(path): sha(path.read_bytes()) for path in codes}
    paths = sorted(p for p in PARSED.glob('RAN1_*.json') if not p.name.startswith('_'))
    # A document owns its libxml style and paragraph tree. Read whole documents
    # sequentially rather than sharing their lazy Python/lxml wrappers across threads.
    reports = [plan_report(path) for path in paths]
    p1path = PHASE1 / 'tdocs.jsonld'
    p1raw = p1path.read_bytes()
    registered = {r['@id']: r['belongsTo'] for r in json.loads(p1raw)['@graph'] if 'belongsTo' in r}
    resolutions, roles = canonical_projection([r['after'] for r in reports], registered)
    artifacts = [plan_artifact(INSTANCES / name, resolutions, 'resolutionId', 'resolutionBelongsTo')
                 for name in ('resolutions_agreements.jsonld', 'resolutions_conclusions.jsonld',
                              'resolutions_working_assumptions.jsonld')]
    artifacts += role_artifacts(reports, registered)
    closure, agenda_records = agenda_closure(reports, artifacts)
    artifacts += closure
    inputs = {**code_fences, relative(p1path): sha(p1raw)}
    for row in reports:
        inputs[row['source']['path']] = row['source']['sha256']
    for record in agenda_records:
        inputs[record['tdocList']['path']] = record['tdocList']['sha256']
    for artifact in closure:
        if artifact['path'].endswith('/agenda_source_supplements.json'):
            inputs.update(artifact['after']['sourceInputs'])
    drift=[name for name,digest in inputs.items() if sha((ROOT/name).read_bytes())!=digest]
    if drift:
        atomic_bytes(args.out/'preflight_failure.json',json.dumps({
            'status':'failed_before_canonical_write','changedInputs':drift,
            'inputSha256':inputs,'reportsRead':len(reports)},ensure_ascii=False,indent=2).encode()+b'\n')
        raise ValueError('Source/code generation changed during planning: '+', '.join(drift))
    proposal = {'mode': 'read_only_plan', 'inputSha256': inputs, 'reports': reports,
                'artifacts': artifacts, 'summary': {
                    'reportsRead': len(reports), 'reportsChanged': sum(bool(r['changes']) for r in reports),
                    'parsedFieldChanges': dict(Counter(c['category'] for r in reports for c in r['changes'])),
                    'changedPlacementAssessments':dict(Counter(c['placementAssessment']['evidenceStatus']
                        for r in reports for c in r['changes'])),
                    'artifactFieldChanges': {Path(r['path']).name: len(r['changes']) for r in artifacts},
                    'sourceReportPlacements': dict(Counter(x['evidenceStatus'] for r in reports for x in r['rolePlacementRecords'])),
                    'sourceReportPlacementMethods': dict(Counter(x['method'] for r in reports for x in r['rolePlacementRecords'])),
                    'sourceAgendaClosure': len(agenda_records)}}
    encoded = json.dumps(proposal, ensure_ascii=False, indent=2).encode() + b'\n'
    atomic_bytes(args.out / 'proposal.json.gz', gzip.compress(encoded, mtime=0))
    if args.apply:
        selected = [r for r in (*reports, *artifacts) if r['changes']]
        apply_files(selected, inputs, args.out)
        proposal['mode'] = 'canonical_files_applied_live_unchanged'
        proposal['finalSha256'] = {r['path']: sha((ROOT / r['path']).read_bytes()) for r in selected}
    compact = {k: v for k, v in proposal.items() if k not in ('reports', 'artifacts')}
    atomic_bytes(args.out / 'status.json',
                 json.dumps(compact, ensure_ascii=False, indent=2).encode() + b'\n')
    print(json.dumps(compact['summary'], ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
