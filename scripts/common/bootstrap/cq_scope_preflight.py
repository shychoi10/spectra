#!/usr/bin/env python3
"""선택한 formal CQ의 필수 회의 조건을 실행 전에 초기 입력과 대조한다.

Spec: docs/common/process/internal_install_guide.md 범위 고르기.
Ontology: authored CQ의 Meeting 회의명과 AgendaItem.meetingNumber 조건을 보존한다.
Cycle: 다운로드·DB 접근 전 범위 사전검증.
배경: 부분 회의 범위가 원래 CQ에 필요한 회의를 제외하면 먼저 진단한다.
사용: run_bootstrap.py의 계획·실행에서 호출한다.
LLM 호출: 0건. 네트워크·DB·파일 쓰기 없음.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import runpy

from bootstrap_runtime import Refused, file_hash
import materialize_formal_cq as cq
import stage_graph as sg
import bounded_scope

GUARD = Path('scripts/tsg/RAN/formal/common/cq_anchor_guard.py')
MEETING_VALUE = re.compile(r'(?:(RAN[1-5])#)?(\d+)(?:bis|b)?(?:-e)?', re.IGNORECASE)


def consumers(root: Path, steps: list[sg.Step]) -> list[tuple[sg.Step, int]]:
    """현재 그래프의 실제 CQ 검증 entry만 선택한다(데이터셋 생성은 제외)."""
    selected = []
    for step in steps:
        if step.kind != 'gate' or step.script is None or step.wg not in cq.WGS:
            continue
        if step.script.parent.name != 'validation' or '_validate' not in step.script.stem:
            continue
        relative = step.script.relative_to(sg.PROJECT_ROOT)
        if 'formal' not in relative.parts:
            continue
        if 'cq_test_dataset.json' not in cq.safe_path(root, relative).read_text(encoding='utf-8'):
            continue
        phases = [part for part in relative.parts if re.fullmatch(r'phase-[1-9]', part)]
        if len(phases) != 1:
            raise Refused(f'{step.key}: CQ 단계의 phase를 확인하지 못했다')
        selected.append((step, int(phases[0].split('-')[1])))
    return selected


def audit(root: Path, steps: list[sg.Step], scope: dict | None,
          all_steps: list[sg.Step] | None = None) -> dict:
    """숫자 범위로 확정할 수 있는 누락만 판정한다. 실제 노드 존재는 원래 guard가 잰다.

    -e/bis 등 정확한 회의 표면형을 폴더 이름에서 추정하여 통과시키지 않는다.
    catalog·원본 seed·승격 seed·scope를 대조하며 출력은 메모리에만 둔다.
    """
    selected = consumers(root, steps)
    report = {'schema': 1, 'stages': [step.key for step, _ in selected],
              'files': {}, 'anchors': [], 'missing': []}
    if bounded_scope.is_bounded(scope):
        bounded_scope.validate_selection(scope)
        report['validation_scope'] = ('selected_meeting_TDocs' if bounded_scope.is_tdoc_scope(scope)
                                      else 'selected_' + '_'.join(scope['selection']['data_kinds']))
        report['full_corpus_CQ_executed'] = False
        if bounded_scope.is_tdoc_scope(scope):
            from bounded_meetings import MEETING_SEED, paths as meeting_paths, selected_folders
            report['selected_meetings'] = {}
            for wg in scope['wgs']:
                report['selected_meetings'][wg] = selected_folders(root, scope, wg)
                seed = sg.seed_store(MEETING_SEED, wg).relative_to(sg.PROJECT_ROOT)
                promoted = (meeting_paths(root, scope, wg)['source'] / 'meeting_list.txt').relative_to(root)
                for relative in (seed, promoted):
                    report['files'][relative.as_posix()] = file_hash(cq.safe_path(root, relative))
        elif bounded_scope.is_meeting_scope(scope):
            from bounded_meetings import MEETING_SEED, check_selected_folders
            report['selected_meetings'] = {}
            for wg in scope['wgs']:
                source = sg.axis.tree_path('corpus', wg=wg, doc_type='meetings', slot='source', root=root)
                work = bounded_scope.material_work_dir(root, scope, wg, 'meetings')
                report['selected_meetings'][wg] = check_selected_folders(root, scope, wg, source=source, work=work)
                seed = sg.seed_store(MEETING_SEED, wg).relative_to(sg.PROJECT_ROOT)
                for relative in (seed, (source / 'meeting_list.txt').relative_to(root)):
                    report['files'][relative.as_posix()] = file_hash(cq.safe_path(root, relative))
        # 원래 authored CQ를 선택한 호출에는 아래의 필수 회의 검사를 그대로 적용한다.
    if not selected or scope is None:
        return report
    files = report['files']

    def remember(relative: Path) -> Path:
        path = cq.safe_path(root, relative)
        files[relative.as_posix()] = file_hash(path)
        return path

    remember(cq.INDEX)
    _, definitions = cq.catalog(root)
    for relative, (_, raw) in definitions.items():
        files[relative] = cq.sha(raw)
    guard = remember(GUARD)
    extract = runpy.run_path(str(guard))['extract_anchors']
    for step, phase in selected:
        remember(step.script.relative_to(sg.PROJECT_ROOT))
        key = (cq.SEEDS / step.wg / f'phase-{phase}.json').as_posix()
        entry, raw = definitions[key]
        for question in json.loads(raw)[entry['question_field']]:
            absent_labels = {declared.split(':', 1)[1]
                             for declared in question.get('absent_by_design', ())
                             if declared.startswith('label:')}
            for anchor in extract(question.get('cypher', '')):
                labels = sorted(set(anchor['labels']) & {'Meeting', 'AgendaItem'})
                meeting_property = (anchor['prop'] == 'meetingNumber'
                                    or (anchor['prop'] == 'canonicalMeetingNumber'
                                        and 'Meeting' in labels))
                if (not meeting_property or not labels
                        or absent_labels.intersection(anchor['labels'])):
                    continue
                match = MEETING_VALUE.fullmatch(anchor['value'])
                if match is None or (match[1] and match[1].upper() != step.wg):
                    raise Refused(f'{step.key}: CQ 검증 대상 회의 형식을 확인해야 한다: {anchor["value"]}')
                report['anchors'].append({'stage': step.key, 'wg': step.wg, 'phase': phase,
                    'question_id': question.get('id', question.get('cq_id')),
                    'labels': labels, 'prop': anchor['prop'],
                    'value': anchor['value'], 'number': int(match[2])})

    all_steps = all_steps if all_steps is not None else sg.expand(sg.load())
    for wg in sorted({row['wg'] for row in report['anchors']}):
        if wg not in scope.get('wgs', []) or wg not in scope.get('requested', {}):
            raise Refused(f'{wg}: CQ 회의 범위를 확인하지 못했다')
        candidates = {}
        for step in all_steps:
            if step.wg == wg:
                for target, spec in zip(step.seeds, step.seed_specs):
                    if sg.is_meeting_list(spec):
                        candidates[target.relative_to(sg.PROJECT_ROOT)] = spec
        if len(candidates) != 1:
            raise Refused(f'{wg}: CQ 회의 목록을 하나로 확인하지 못했다')
        target, spec = next(iter(candidates.items()))
        source = sg.seed_store(spec, wg).relative_to(sg.PROJECT_ROOT)
        original = sg.meeting_names(remember(source).read_text(encoding='utf-8'), wg)
        actual = sg.meeting_names(remember(target).read_text(encoding='utf-8'), wg)
        if scope.get('written', {}).get(target.as_posix()) != files[target.as_posix()]:
            raise Refused(f'{wg}: 준비한 회의 목록 SHA가 달라졌다')
        try:
            expected = sg.select_meetings(original, wg, scope['requested'][wg],
                                          scope.get('meeting_filters', {}).get(wg))
        except ValueError as exc:
            raise Refused(str(exc)) from exc
        if actual != expected or actual != scope.get('meetings', {}).get(wg):
            raise Refused(f'{wg}: scope와 원본·승격 회의 목록이 다르다')
        numbers = {sg.meeting_number(name) for name in actual}
        report['missing'].extend(row for row in report['anchors']
                                 if row['wg'] == wg and row['number'] not in numbers)
    # 읽는 동안 바뀐 catalog/코드/초기 입력을 새로운 범위의 증거로 취급하지 않는다.
    for relative, expected_hash in files.items():
        if file_hash(cq.safe_path(root, relative)) != expected_hash:
            raise Refused('CQ 범위 사전검증 도중 입력이 바뀌었다')
    return report


def diagnostics(report: dict) -> list[str]:
    rows = []
    for missing in report['missing']:
        rows.append(f"  {missing['stage']} / {missing['question_id']}: "
                    f"{','.join(missing['labels'])}.{missing.get('prop', 'meetingNumber')}="
                    f"{missing['value']} (선택 회의 없음)")
    return rows


def require(report: dict) -> None:
    if report['missing']:
        raise Refused('선택 CQ에 필요한 회의가 범위에서 빠졌다. CQ를 유지한 범위를 고른다:\n'
                      + '\n'.join(diagnostics(report)))
