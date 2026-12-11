#!/usr/bin/env python3
"""선택 TDoc 구축에 명시한 회의를 추가하고 별도 실행 세대로 검증한다.

Spec: docs/common/process/internal_update_guide.md의 제한 회의 추가 구축.
Ontology: 누적 TDoc KG와 회의별 본문·벡터 신원을 연결한다.
Cycle: 읽기 전용 계획 → 기존 계약 대조 → 수집 → KG → 벡터 → 범위 CQ.
기본 실행은 계획만 출력한다. --execute가 공식 원문과 로컬 DB에 접근한다.
초기 scope.json·bootstrap state·기대수 계약은 그대로 보관한다.
배경: 작은 회의 구축을 완료한 뒤 전체 WG 다운로드 없이 다음 회의를 추가한다.
사용: python bounded_meeting_update.py --scope RAN1:117-118 --plan
LLM 호출: 없음. 실행 시 기존 Phase-0·1·6과 고정 로컬 임베딩을 사용한다.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import MethodType, SimpleNamespace

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bounded_scope as bs
import stage_graph as sg
from atomic_io import write_json_atomic
from bootstrap_runtime import (Refused, bootstrap_lock, code_manifest,
                               file_manifest, inherited_lock_fd, lock_fds, relative_file)

ROOT = sg.PROJECT_ROOT
sys.path.insert(0, str(ROOT / 'scripts/common'))
SCOPE = Path('logs/common/bootstrap/scope.json')
INITIAL_STATE = Path('logs/common/bootstrap/state.json')
CQ_METRICS = '__SPECTRA_BOUNDED_CQ__'


def require(condition, message: str) -> None:
    if not condition:
        raise Refused(message)


def read_json(root: Path, path: Path) -> dict:
    relative_file(root, path)
    value = json.loads(path.read_text(encoding='utf-8'))
    require(isinstance(value, dict), '실행 계약은 JSON 객체여야 합니다')
    return value


def save_json(root: Path, path: Path, value: dict) -> None:
    relative_file(root, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, value, mode=0o600)


def checksum(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def load_normalizer(wg: str):
    """계획에서도 실제 Phase-10의 폴더 정규화 규칙을 사용한다."""
    path = sg.axis.tree_path('scripts', wg=wg, phase=10) / 'core/config_loader.py'
    spec = importlib.util.spec_from_file_location('_bounded_update_config_' + wg, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.normalize_meeting_id


def history_path(root: Path, scope: dict) -> Path:
    path = root / 'logs/common/bootstrap/bounded' / scope['namespace'] / 'updates/state.json'
    relative_file(root, path)
    return path


def initial_contract(root: Path) -> tuple[dict, dict]:
    scope = bs.load_contract(root)
    require(bs.is_tdoc_scope(scope), '회의 추가 구축은 완료된 bounded TDoc 환경에서 실행합니다')
    state = read_json(root, root / INITIAL_STATE)
    require(state.get('context', {}).get('scope') == scope,
            '초기 구축 상태와 저장된 선택 범위가 다릅니다')
    steps = state.get('steps')
    required = {step.key for step in sg.expand_for_scope(sg.load(), scope)}
    require(isinstance(steps, dict) and required and required <= set(steps)
            and all(isinstance(row, dict) and row.get('status') == 'done'
                    and row.get('exit') == 0 for row in steps.values()),
            '초기 구축의 모든 단계를 완료한 뒤 회의를 추가합니다')
    require(isinstance(state.get('artifacts'), dict) and state['artifacts']
            and isinstance(state.get('resources'), dict),
            '초기 파일·DB checkpoint가 없습니다')
    return scope, state


def validate_history(root: Path, scope: dict, history: dict) -> None:
    """추가 기록의 필수 신원과 완료 목록을 파일·DB 접속 없이 확인한다."""
    require(history.get('schema') == 1 and history.get('scope_digest') == bs.selection_digest(scope),
            '추가 세대의 초기 범위 신원이 다릅니다')
    require(history.get('initial') == file_manifest(root, [root / SCOPE, root / INITIAL_STATE]),
            '초기 scope 또는 bootstrap 상태가 변경되었습니다')
    require(all(isinstance(history.get(key), dict) and history[key]
                for key in ('frozen', 'files', 'resources')),
            '추가 세대의 파일·DB checkpoint가 없습니다')
    require(isinstance(history.get('completed'), list), '추가 완료 목록의 형식이 다릅니다')
    for row in history['completed']:
        require(isinstance(row, dict) and row.get('wg') in scope['wgs']
                and isinstance(row.get('meetings'), list) and row['meetings']
                and all(isinstance(folder, str) for folder in row['meetings']),
                '추가 완료 회의의 형식이 다릅니다')
    active = history.get('active')
    require(active is None or isinstance(active, dict), '진행 중인 추가 세대의 형식이 다릅니다')


def plan(root: Path, *, scope_option: str, meetings=(), exclude_meetings=()) -> dict:
    """파일만 읽어 새 회의 집합을 확정한다. 디렉터리·잠금·네트워크를 만들지 않는다."""
    from prepare_scope import parse_scope
    from common.operation_targets import explicit_meeting_folder
    scope, initial = initial_contract(root)
    wg, bounds = parse_scope(scope_option)
    require(wg in scope['wgs'], '초기 구축에 포함된 WG 안에서 회의를 추가합니다')
    require(bounds is None and meetings or bounds is not None and None not in bounds,
            '닫힌 회의 번호 범위 또는 정확한 --meeting WG:폴더를 지정합니다')
    normalize = load_normalizer(wg)
    filters = {}
    for key, values in (('include', meetings), ('exclude', exclude_meetings)):
        names = []
        for value in values:
            selected_wg, separator, folder = value.partition(':')
            require(separator and selected_wg == wg, '회의 폴더는 같은 WG:폴더로 지정합니다')
            explicit_meeting_folder(folder, meeting_id=normalize(folder, wg=wg),
                                    wg=wg, normalize=normalize)
            require(bool(normalize(folder, wg=wg)), '실행 대상 회의가 아닌 폴더입니다')
            names.append(folder)
        if names:
            filters[key] = names
    seed = HERE / 'seeds' / f'meeting_list_{wg.lower()}.txt'
    names = sg.meeting_names(seed.read_text(encoding='utf-8'), wg)
    numbers = [number for folder in names if (number := sg.meeting_number(folder)) is not None]
    if bounds is not None:
        require(numbers and min(numbers) <= bounds[0] <= bounds[1] <= max(numbers),
                '번호 범위가 배포 기준 회의 목록 밖입니다. 새 회의는 --scope ' + wg
                + ' --meeting ' + wg + ':정확한_FTP_폴더로 지정하세요')
    # 새로 공개된 정확한 폴더는 기존 목록의 끝 번호와 독립적으로 명시할 수 있다.
    # 원격 존재·무결성은 실행의 기존 Phase-10 수집기가 확인한다.
    names = list(dict.fromkeys([*names, *filters.get('include', [])]))
    selected = sg.select_meetings(names, wg, bounds, filters)
    require(selected, '선택한 회의가 없습니다. 새 회의는 정확한 FTP 폴더로 지정하세요')
    ids = [normalize(folder, wg=wg) for folder in selected]
    require(all(ids) and len(ids) == len(set(ids)),
            '같은 회의의 대체 폴더가 겹칩니다. --meeting으로 사용할 폴더를 하나 선택하세요')
    prior = history_path(root, scope)
    history = read_json(root, prior) if prior.exists() else None
    if history is not None:
        validate_history(root, scope, history)
    completed = {name: list(values) for name, values in scope['meetings'].items()}
    for row in (history or {}).get('completed', []):
        completed[row['wg']].extend(row['meetings'])
    existing_ids = {normalize(folder, wg=wg) for folder in completed[wg]}
    require(not existing_ids.intersection(ids),
            '이미 구축한 회의가 포함되어 있습니다. 기존 회의 갱신과 새 회의 추가를 구분하세요')
    selection = {'wg': wg, 'meetings': selected, 'meeting_ids': ids,
                 'requested': bounds, 'meeting_filters': filters}
    generation = checksum({'scope_digest': bs.selection_digest(scope), 'selection': selection})[:16]
    active = (history or {}).get('active')
    require(not active or active.get('generation') == generation,
            '완료되지 않은 추가 세대를 같은 선택 조건으로 먼저 마칩니다')
    return {'schema': 1, 'execute': False, 'writes': 0, 'network': 0,
            'options': {'scope_option': scope_option, 'meetings': list(meetings),
                        'exclude_meetings': list(exclude_meetings)},
            'initial': file_manifest(root, [root / SCOPE, root / INITIAL_STATE]),
            'scope_digest': bs.selection_digest(scope), 'initial_namespace': scope['namespace'],
            'generation': generation, 'selection': selection,
            'cumulative_meetings': {**completed, wg: [*completed[wg], *selected]},
            'processing_scope': {'collect': selected, 'kg': 'cumulative TDoc input',
                                 'vectors': selected, 'cq': 'cumulative TDoc-only checks'},
            'coverage': ['TDoc metadata KG', 'TDoc body and vectors'],
            'state': relative_file(root, prior)}


def data_roots(root: Path, scope: dict) -> list[Path]:
    roots = []
    for wg in scope['wgs']:
        roots.append(sg.axis.tree_path('ontology_intermediate', wg=wg, root=root))
        for tree in ('corpus', 'ontology_input', 'ontology_output', 'vectordb_parsed'):
            for kind in sg.axis.DOC_TYPES_BY_TREE[tree]:
                roots.append(sg.axis.tree_path(tree, wg=wg, doc_type=kind, root=root))
        for phase in range(1, 10):
            roots.append(sg.axis.tree_path('ontology_instances', wg=wg, phase=phase, root=root))
    return sorted(set(roots))


def snapshot(root: Path, scope: dict, retained: dict) -> dict:
    paths = {root / name for name in retained}
    for base in data_roots(root, scope):
        relative_file(root, base)
        if base.exists():
            for path in base.rglob('*'):
                relative_file(root, path)
                if path.is_file():
                    paths.add(path)
    return file_manifest(root, paths)


def verify_files(root: Path, expected: dict, label: str) -> None:
    require(isinstance(expected, dict) and expected,
            label + ' 파일 checkpoint가 없습니다')
    require(file_manifest(root, [root / name for name in expected]) == expected,
            label + ' 파일이 변경되거나 누락되었습니다')


def require_source_folders(root: Path, scope: dict, cumulative: dict) -> None:
    """명시 회의 밖의 원문·변환 폴더가 전역 Phase-1에 들어가지 않도록 막는다."""
    for wg in scope['wgs']:
        for slot in ('source', 'derived'):
            base = sg.axis.tree_path('corpus', wg=wg, doc_type='meetings', slot=slot, root=root)
            relative_file(root, base)
            for child in base.iterdir() if base.exists() else []:
                relative_file(root, child)
                if child.is_dir():
                    require(child.name in cumulative[wg], '추가 승인 범위 밖의 회의 폴더가 있습니다')


def load_pipeline(root: Path, wg: str):
    """WG별 모듈 이름이 섞이지 않도록 단일 WG의 진입점을 읽는다."""
    from prepare_inputs import load_module
    for name in list(sys.modules):
        if name in {'core', 'validation'} or name.startswith(('core.', 'validation.')):
            del sys.modules[name]
    path = sg.axis.tree_path('scripts', wg=wg, phase=10, root=root) / 'pipelines/meeting_pipeline.py'
    return load_module(path, '_bounded_meeting_update_' + wg)


def attach_runner(worker, root: Path, directory: Path, env: dict, monitor, runtime) -> None:
    """기존 Task를 재사용하면서 자식의 자원 감시·로그·비밀값 제거를 공통 적용한다."""
    from process_stream import stream_command
    sequence = 0
    secrets = runtime.secret_values(env)

    def run_script(self, script_path, args=None, description=''):
        nonlocal sequence
        sequence += 1
        path = directory / f'{sequence:02d}-{script_path.stem}.log'
        relative_file(root, path)
        metrics = {}
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            def record(line):
                nonlocal metrics
                stream.write(runtime.redact(line, secrets))
                stream.flush()
                if line.startswith(self._METRICS_MARKER):
                    metrics = json.loads(line[len(self._METRICS_MARKER):])
                    require(isinstance(metrics, dict), '하위 처리 메트릭은 JSON 객체여야 합니다')
            code = stream_command([sys.executable, '-B', str(script_path), *(args or [])],
                                  record, cwd=script_path.parent, env=env,
                                  pass_fds=lock_fds(root), resource_check=monitor)
        require(code == 0, f'{description or script_path.name} 실패(exit {code}). '
                + relative_file(root, path) + '에서 원인을 확인하세요')
        return metrics
    worker._run_script = MethodType(run_script, worker)


def validate_connected(root: Path, wg: str) -> dict:
    import bounded_meetings
    return bounded_meetings.validate_connected_documents(
        root, bounded_meetings.read_instance_documents(root, wg))


def validate_cumulative(root: Path, module, wg: str, folders: list[str]) -> dict:
    """초기 검증과 같은 helper로 누적 KG·본문·벡터·검색 신원을 확인한다."""
    import bounded_meetings
    expected = {module.normalize_meeting_id(folder, wg=wg) for folder in folders}
    base = sg.axis.tree_path('vectordb_parsed', wg=wg, doc_type='tdocs', root=root)
    names = []
    for path in sorted(base.iterdir()):
        relative_file(root, path)
        if path.is_dir():
            require(module.canonicalize_meeting_id(path.name, wg=wg) in expected,
                    '누적 회의 밖의 파싱 산출물이 있습니다')
            names.append(path.name)
    require(names and {module.canonicalize_meeting_id(name, wg=wg) for name in names} == expected,
            '누적 선택 회의의 파싱 산출물이 누락되었습니다')
    documents = bounded_meetings.read_instance_documents(root, wg)
    connected = bounded_meetings.validate_connected_documents(root, documents)
    chunks = bounded_meetings.read_chunk_rows(root, wg, names)
    sources = read_company_sources(wg)
    validate_company_sources(chunks, sources)
    result = bounded_meetings.validate_cumulative_tdocs(root, wg, documents, chunks, folders, names)
    return {**result, 'connected_shacl': connected, 'company_source_consistency': True}


def read_company_sources(wg: str) -> dict:
    """원래 Phase-6 파서가 사용하는 현재 KG의 회사명·제목을 읽는다."""
    from common import credentials
    from neo4j import GraphDatabase
    with GraphDatabase.driver(sg.axis.bolt_uri(wg), auth=credentials.neo4j_auth()) as driver:
        with driver.session(default_access_mode='READ') as session:
            rows = session.execute_read(lambda tx: [dict(row) for row in tx.run(
                'MATCH (t:Tdoc) OPTIONAL MATCH (t)-[:SUBMITTED_BY]->(c:Company) '
                'RETURN t.tdocNumber AS number,t.title AS title,collect(DISTINCT c.companyName) AS sources')])
    result = {}
    for row in rows:
        require(row['number'] not in result, '회사 출처 검사에서 TDoc 번호가 중복되었습니다')
        result[row['number']] = row
    return result


def validate_company_sources(chunks: list[dict], metadata: dict) -> None:
    """첨부 TDoc의 부모 조회 규칙을 유지하며 이전 청크의 회사 필터가 낡았는지 확인한다."""
    from common.tdoc_number import parent_tdoc_number
    for row in chunks:
        record = metadata.get(row['tdocNumber'])
        parent = parent_tdoc_number(row['tdocNumber'])
        if parent and not (record and (record.get('title') or record.get('sources'))):
            record = metadata.get(parent) or record
        companies = (record or {}).get('sources', [])
        require(isinstance(companies, list)
                and all(value is None or isinstance(value, str) for value in companies),
                'KG의 Company 회사명 목록 형식이 다릅니다')
        expected = [value for value in companies if value]
        source = row.get('source')
        require(isinstance(source, list) and all(isinstance(value, str) for value in source),
                '본문 청크의 source 회사명 목록 형식이 다릅니다')
        require(set(source) == set(expected), row['tdocNumber']
                + ': 누적 KG와 기존 벡터 입력의 제출 회사(source)가 다릅니다. '
                '회사 정규화에 따른 기존 payload 갱신을 별도로 검토하세요. '
                '이 추가 실행은 이전 벡터를 자동 재임베딩하거나 덮어쓰지 않습니다')


def verify_phase1_changes(root: Path, wg: str, before: dict, current: dict) -> None:
    """KG 적재 전에는 재생성한 Phase-1 문서·회사 정규화 파일의 변화만 허용한다."""
    allowed = [sg.axis.tree_path('ontology_instances', wg=wg, phase=1, root=root),
               sg.axis.tree_path('ontology_intermediate', wg=wg, root=root) / 'phase-1']
    changed = [root / name for name in set(before) | set(current) if before.get(name) != current.get(name)]
    require(all(any(path.is_relative_to(base) for base in allowed) for path in changed),
            'KG 적재 전 Phase-1 생성 영역 밖의 파일이 변경되었습니다')


def check_active_generation(root: Path, generation: str, *, connected_only: bool = False) -> dict:
    """상속 잠금을 가진 검증 자식만 고정된 진행 세대를 검사한다."""
    require(inherited_lock_fd(root) is not None, 'CQ 내부 실행에는 상속된 구축 잠금이 필요합니다')
    require(len(generation) == 16 and all(value in '0123456789abcdef' for value in generation),
            'CQ 세대 식별자의 형식이 다릅니다')
    scope, _ = initial_contract(root)
    history = read_json(root, history_path(root, scope))
    validate_history(root, scope, history)
    active = history.get('active') or {}
    stage = 'kg' if connected_only else 'cq'
    require(active.get('generation') == generation and active.get('status') == 'running'
            and active.get('stage') == stage, '현재 실행 중인 검증 단계의 세대가 아닙니다')
    require(code_manifest(root) == active.get('code'), 'CQ 실행 코드가 변경되었습니다')
    verify_files(root, history['frozen'], '보존 원문·초기 계약')
    proposal = active['proposal']
    wg = proposal['selection']['wg']
    current = snapshot(root, scope, history['files'])
    if connected_only:
        verify_phase1_changes(root, wg, history['files'], current)
    else:
        require(current == history['files'], 'CQ 시작 전 파일 checkpoint가 변경되었습니다')
    import run_bootstrap
    require(run_bootstrap.resource_checkpoint() == history['resources'],
            '검증 시작 전 DB checkpoint가 변경되었습니다')
    require_source_folders(root, scope, proposal['cumulative_meetings'])
    result = (validate_connected(root, wg) if connected_only else
              validate_cumulative(root, load_pipeline(root, wg), wg, proposal['cumulative_meetings'][wg]))
    require(result.get('passed') is True, '누적 TDoc CQ가 실패했습니다')
    action = 'connected' if connected_only else 'cq'
    path = history_path(root, scope).parent / generation / f'{action}-report.json'
    save_json(root, path, {'generation': generation, 'result': result})
    return {'generation': generation, 'action': action, 'passed': True}


def run_cq(root: Path, directory: Path, env: dict, monitor, runtime, generation: str) -> dict:
    return run_validation(root, directory, env, monitor, runtime, generation, action='cq')


def run_connected(root: Path, directory: Path, env: dict, monitor, runtime, generation: str) -> dict:
    return run_validation(root, directory, env, monitor, runtime, generation, action='connected')


def run_validation(root: Path, directory: Path, env: dict, monitor, runtime,
                   generation: str, *, action: str) -> dict:
    """SHACL·모델을 읽는 검증도 감시되는 자식 프로세스에서 실행한다."""
    worker = SimpleNamespace(_METRICS_MARKER=CQ_METRICS)
    attach_runner(worker, root, directory, env, monitor, runtime)
    args = ['--check-generation', generation]
    if action == 'connected':
        args.append('--connected-only')
    metrics = worker._run_script(root / 'scripts/common/bootstrap/bounded_meeting_update.py',
                                 args, '누적 TDoc 검증: ' + action)
    require(metrics == {'generation': generation, 'action': action, 'passed': True},
            '검증 자식 완료 기록이 다릅니다')
    report = read_json(root, directory.parent / f'{action}-report.json')
    require(report.get('generation') == generation and report.get('result', {}).get('passed') is True,
            'CQ 보고서의 세대 또는 완료 결과가 다릅니다')
    return report['result']


def check_model_identity(initial: dict) -> None:
    """초기 구축과 같은 로컬 모델 파일을 실제 해시로 확인한다."""
    import doctor
    expected = {'repo': doctor.BGE_M3_REPO, 'revision': doctor.BGE_M3_REVISION,
                'files': doctor.BGE_M3_FILES}
    require(initial.get('context', {}).get('model') == expected,
            '초기 구축과 현재 코드의 고정 임베딩 모델 계약이 다릅니다')
    report = doctor.Report()
    doctor.check_model(report)
    require(not report.count('FAIL'), '고정 로컬 모델 파일을 확인하지 못했습니다')


def prior_input_files(root: Path, scope: dict) -> list[Path]:
    paths = []
    for wg in scope['wgs']:
        lists = sg.axis.tree_path('ontology_input', wg=wg, doc_type='meetings', root=root) / 'TDoc_List'
        counts = root / 'logs/common/bootstrap/formal-p1-contracts' / wg
        for base in (lists, counts):
            relative_file(root, base)
            if base.exists():
                paths.extend(path for path in base.rglob('*') if path.is_file())
    return paths


def resource_environment(runtime, venv: Path) -> dict:
    """직접 실행에도 메모리 여유 기준과 실제 Python 프로필을 자식에게 전달한다."""
    from python_profiles import PROFILE_ENV, check_environment_profile, select_profile
    env = dict(runtime.child_env())
    env.setdefault('SPECTRA_MIN_AVAILABLE_MEMORY_BYTES', str(2 * 1024 ** 3))
    profile = select_profile(environment=venv, environ=env)
    check_environment_profile(profile, venv)
    env[PROFILE_ENV] = profile
    return env


def execute(root: Path, proposal: dict, *, retry: bool = False) -> dict:
    """초기 계약과 이전 세대 checkpoint가 같은 환경에만 새 회의를 추가한다."""
    import run_bootstrap as runtime
    import bounded_meetings
    from common.operation_targets import canonical_neo4j_errors
    from common.update_runtime import update_execution_lock
    from resource_preflight import preflight, runtime_monitor
    scope, initial = initial_contract(root)
    wg = proposal['selection']['wg']
    state_path = history_path(root, scope)
    directory = state_path.parent / proposal['generation']
    relative_file(root, directory)
    with bootstrap_lock(root), update_execution_lock(root, wg):
        require(plan(root, **proposal['options']) == proposal,
                '계획을 확인한 뒤 초기 구축 또는 추가 세대의 선택 상태가 바뀌었습니다')
        scope, initial = initial_contract(root)
        history = read_json(root, state_path) if state_path.exists() else None
        initial_files = file_manifest(root, [root / SCOPE, root / INITIAL_STATE])
        resources = runtime.resource_checkpoint()
        if history is None:
            require(not retry, '--retry는 기록된 부분 실패 세대에 사용합니다')
            require(resources == initial['resources'], '초기 구축 후 DB checkpoint가 달라졌습니다')
            verify_files(root, initial['artifacts'], '초기 산출')
            frozen = dict(initial_files)
            frozen.update(scope['written'])
            for group in scope['wgs']:
                for name in ('source_manifest', 'body_manifest'):
                    manifest = getattr(bounded_meetings, name)(root, scope, group)
                    frozen.update(manifest['files'])
                receipt = bounded_meetings.paths(root, scope, group)['work'] / 'receipts/cq.json'
                cq = read_json(root, receipt)
                require(cq.get('result', {}).get('passed') is True,
                        '초기 선택 회의의 CQ 완료 기록이 없습니다')
                frozen.update(file_manifest(root, [receipt]))
            frozen.update(file_manifest(root, prior_input_files(root, scope)))
            history = {'schema': 1, 'scope_digest': bs.selection_digest(scope),
                       'initial': initial_files, 'frozen': frozen, 'completed': [],
                       'files': snapshot(root, scope, initial['artifacts']), 'resources': resources}
        validate_history(root, scope, history)
        require(history.get('initial') == initial_files, '초기 구축 계약이 변경되었습니다')
        verify_files(root, history['frozen'], '보존 원문·초기 계약')
        active = history.get('active')
        require(not active or active.get('generation') == proposal['generation'],
                '진행 중인 추가 세대가 다른 선택 조건을 사용합니다')
        require(not active or retry, '부분 실행을 확인한 뒤 같은 명령에 --retry를 추가합니다')
        require(not retry or active, '재시도할 부분 실행이 없습니다')
        require(resources == history['resources'], '추가 구축 DB checkpoint가 달라졌습니다')
        require(snapshot(root, scope, history['files']) == history['files'],
                '추가 구축 파일 checkpoint가 달라졌습니다')
        require_source_folders(root, scope, proposal['cumulative_meetings'])
        code = code_manifest(root)
        if active:
            require(active.get('code') == code and active.get('proposal') == proposal,
                    '추가 실행의 코드 또는 선택 조건이 변경되었습니다')
        else:
            active = {'generation': proposal['generation'], 'proposal': proposal,
                      'code': code, 'done': [], 'results': {}}
            history['active'] = active
        module = load_pipeline(root, wg)
        config = module.load_config()
        require(not config.source_manifest, '전체 새 회의 추가에는 selected_files 설정을 사용하지 않습니다')
        require(not canonical_neo4j_errors(config, wg), 'Phase-10 Neo4j 설정이 현재 WG 대상과 다릅니다')
        require(config.qdrant_host == 'localhost' and config.qdrant_port == 6333
                and config.qdrant_tdoc_collection == sg.axis.qdrant_collection(wg, 'tdoc_chunks'),
                '선택 TDoc 구축과 같은 기본 Qdrant 컬렉션을 사용합니다')
        check_model_identity(initial)
        env = resource_environment(runtime, Path(sys.prefix))
        budget = preflight(repo=root, venv=Path(sys.prefix), state_path=directory / 'resources.json',
                           run_key='bounded-meeting-update:' + proposal['generation'], environ=env)
        env.update(budget['environment'])
        monitor = runtime_monitor(root, Path(sys.prefix), env)
        directory.mkdir(parents=True, exist_ok=True)
        save_json(root, directory / 'plan.json', proposal)
        save_json(root, state_path, history)
        jobs = [('collect:' + folder, folder, 'collect') for folder in proposal['selection']['meetings']]
        jobs.append(('kg', proposal['selection']['meetings'][0], 'kg'))
        jobs.extend(('vectors:' + folder, folder, 'vectors') for folder in proposal['selection']['meetings'])
        jobs.append(('cq', None, 'cq'))
        for key, folder, action in jobs:
            if key in active['done']:
                continue
            monitor()
            verify_files(root, history['frozen'], '보존 원문·초기 계약')
            require(code_manifest(root) == code, '추가 실행 도중 코드·설정이 변경되었습니다')
            require(snapshot(root, scope, history['files']) == history['files'],
                    '단계 사이에 구축 파일이 변경되었습니다')
            require(runtime.resource_checkpoint() == history['resources'],
                    '단계 사이에 DB checkpoint가 변경되었습니다')
            active.update(status='running', stage=key)
            save_json(root, state_path, history)
            try:
                stage_dir = directory / key.replace(':', '-')
                relative_file(root, stage_dir)
                stage_dir.mkdir(exist_ok=True)
                if action == 'cq':
                    result = run_cq(root, stage_dir, env, monitor, runtime, proposal['generation'])
                    active['results'][key] = result
                    require(result['passed'], '누적 선택 회의의 TDoc 전용 CQ가 실패했습니다')
                else:
                    worker = module.MeetingPipeline(config, None,
                        module.normalize_meeting_id(folder, wg=wg), ftp_folder=folder)
                    attach_runner(worker, root, stage_dir, env, monitor, runtime)
                    if action == 'collect':
                        result = worker._task_1_collect(tdoc_only=True)
                    elif action == 'kg':
                        result = worker._task_2_kg_tdoc(before_load=lambda: run_connected(
                            root, stage_dir, env, monitor, runtime, proposal['generation']))
                    else:
                        result = worker._task_4_vdb_tdoc(workers=1)
                    require(isinstance(result, dict), f'{key}: 완료 메트릭이 없습니다')
                verify_files(root, history['frozen'], '보존 원문·초기 계약')
                require_source_folders(root, scope, proposal['cumulative_meetings'])
                history['files'] = snapshot(root, scope, history['files'])
                history['resources'] = runtime.resource_checkpoint()
                active['results'][key] = result
                active['done'].append(key)
                active.update(status='ready', stage=None)
                save_json(root, state_path, history)
                print(f'완료: {key}', flush=True)
            except BaseException as error:
                active.update(status='failed', stage=key, error=type(error).__name__)
                # 실패한 단계가 만든 부분 자료도 별도 checkpoint로 보존한다.
                # 조회까지 실패하면 기존 checkpoint를 유지해 다음 실행이 안전하게 거절되게 한다.
                try:
                    history['files'] = snapshot(root, scope, history['files'])
                    history['resources'] = runtime.resource_checkpoint()
                finally:
                    save_json(root, state_path, history)
                raise
        receipt = {'schema': 1, 'scope_digest': proposal['scope_digest'],
                   'generation': proposal['generation'], 'wg': wg,
                   'meetings': proposal['selection']['meetings'], 'coverage': 'tdoc_only',
                   'passed': True, 'results': active['results'], 'resources': history['resources']}
        receipt_path = directory / 'result.json'
        save_json(root, receipt_path, receipt)
        history['frozen'].update(file_manifest(root, [receipt_path]))
        # 다음 세대에서도 이미 받은 원문·변환본·TDoc 목록은 교체하지 않는다.
        for slot in ('source', 'derived'):
            base = sg.axis.tree_path('corpus', wg=wg, doc_type='meetings', slot=slot, root=root)
            history['frozen'].update(file_manifest(root, [path for path in base.rglob('*') if path.is_file()]))
        lists = sg.axis.tree_path('ontology_input', wg=wg, doc_type='meetings', root=root) / 'TDoc_List'
        history['frozen'].update(file_manifest(root, [path for path in lists.glob('*') if path.is_file()]))
        history['completed'].append({'generation': proposal['generation'], 'wg': wg,
                                     'meetings': proposal['selection']['meetings'],
                                     'receipt': relative_file(root, receipt_path)})
        history.pop('active')
        save_json(root, state_path, history)
        return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--scope', metavar='WG[:시작-끝]')
    parser.add_argument('--meeting', action='append', default=[], metavar='WG:폴더')
    parser.add_argument('--exclude-meeting', action='append', default=[], metavar='WG:폴더')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--plan', action='store_true', help='파일만 읽어 계획 출력(기본값)')
    mode.add_argument('--execute', action='store_true', help='명시한 회의를 실제로 추가 구축')
    parser.add_argument('--retry', action='store_true', help='같은 선택 조건의 부분 실패 단계 재실행')
    parser.add_argument('--check-generation', help=argparse.SUPPRESS)
    parser.add_argument('--connected-only', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.check_generation:
        if args.scope or args.execute or args.plan or args.retry or args.meeting or args.exclude_meeting:
            parser.error('내부 CQ 실행은 다른 옵션과 함께 사용하지 않습니다')
        try:
            print(CQ_METRICS + json.dumps(check_active_generation(ROOT, args.check_generation,
                                          connected_only=args.connected_only),
                                          ensure_ascii=False))
            return 0
        except Exception as error:
            detail = str(error) if isinstance(error, Refused) else type(error).__name__
            print(f'CQ 중단: {detail}', file=sys.stderr)
            return 1
    if not args.scope:
        parser.error('--scope를 지정합니다')
    if args.connected_only:
        parser.error('--connected-only는 내부 검증 실행에만 사용합니다')
    if args.retry and not args.execute:
        parser.error('--retry는 --execute와 함께 사용합니다')
    try:
        proposal = plan(ROOT, scope_option=args.scope, meetings=args.meeting,
                        exclude_meetings=args.exclude_meeting)
        result = execute(ROOT, proposal, retry=args.retry) if args.execute else proposal
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as error:
        detail = str(error) if isinstance(error, Refused) else type(error).__name__
        print(f'중단: {detail}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
