#!/usr/bin/env python3
"""fresh_contract.py — 새 설치의 E-1 기준과 E-3 실제 커버리지를 변경 없이 저장한다.

Spec: 각 WG email_ontology_specs §3.5; hard_anchor_spec §8.
Ontology: email-ontology ANCHORS channel-null 보존량과 Section KG∩VDB 커버리지.
Cycle: 정규화 → E-1 CQ 준비 → 적재·CQ → 최초 기준 → E-3 → 커버리지 → 기존 CQ.
배경: 이전 DB의 수치를 복사하지 않고 현재 원문·scope·DB·구축 신원에 측정을 결속한다.
사용: bootstrap initialize_fresh_contract.py 또는 기존 E-3 CQ main에서 호출한다.
LLM 호출: 없음. 측정은 Neo4j READ 세션과 Qdrant payload scroll만 사용한다.
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/common/bootstrap'))
from bootstrap_runtime import Refused, file_hash, relative_file  # noqa: E402

FRESH_ROOT = Path('logs/common/bootstrap/email-e3-contracts')
FRESH_ROOT_ENV = 'SPECTRA_EMAIL_E3_CONTRACT_ROOT'
CONFIG = Path('ontology/config/tsg/RAN/email/common/e1_cq_templates.json')
CONFIG_E2 = Path('ontology/config/tsg/RAN/email/common/e2_cq_questions.json')
E3_PRODUCERS = ('reset', 'embed', 'hard_anchors', 'theta_prune', 'deterministic', 'cr_probe', 'cr_anchors')
E3_INPUTS = ('resolution_embed_run.log', 's3_semantic_channel_stats.json',
             's4_theta_derivation.json', 's4_deterministic_channel_stats.json',
             'verification/cr_channel_s1_probe.json', 's4_cr_channel_stats.json')


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n').encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def read(path):
    relative_file(ROOT, path)
    return json.loads(path.read_text(encoding='utf-8'))


def immutable_bytes(path, content):
    relative_file(ROOT, path)
    if path.exists():
        if path.read_bytes() != content:
            raise Refused('E-3 불변 산출이 다르다: ' + relative_file(ROOT, path))
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.e3-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != content:
                raise Refused('E-3 불변 산출이 생성 중 달라졌다')
    finally:
        os.unlink(temporary)


def immutable(path, value):
    immutable_bytes(path, canonical(value))


def directory(wg):
    if wg not in [f'RAN{n}' for n in range(1, 6)]:
        raise Refused('E-3 WG가 허용 범위 밖이다')
    configured = os.environ.get(FRESH_ROOT_ENV)
    base = Path(configured) if configured else None
    if base is not None and not base.is_absolute():
        base = ROOT / base
    if base is None or base.resolve() != (ROOT / FRESH_ROOT).resolve():
        raise Refused('E-3 최초 계약에는 설치기의 명시적 고정 계약 루트가 필요하다')
    result = ROOT / FRESH_ROOT / wg
    for path in (result, *result.parents):
        if path == ROOT:
            break
        if path.is_symlink():
            raise Refused('E-3 고정 계약 루트의 symlink는 지원하지 않는다')
    relative_file(ROOT, result)
    return result


def recorded(state, path):
    name = relative_file(ROOT, path)
    expected = state.get('artifacts', {}).get(name)
    if not expected or not path.is_file() or file_hash(path) != expected:
        raise Refused('E-3 선행 산출물의 SHA가 설치 상태에 기록된 값과 다르다: ' + name)
    return expected


def completed(state, key):
    value = state.get('steps', {}).get(key, {})
    if value.get('status') != 'done' or value.get('exit') != 0:
        raise Refused('E-3 선행 단계가 완료되지 않았다: ' + key)
    return value


def context(wg):
    directory(wg)
    state = read(ROOT / 'logs/common/bootstrap/state.json')
    scope_path = ROOT / 'logs/common/bootstrap/scope.json'
    scope = read(scope_path)
    if state.get('schema') != 2 or not state.get('started') or state.get('context', {}).get('scope') != scope:
        raise Refused('E-3 최초 계약에 신원이 있는 진행 중 설치가 필요하다')
    if wg not in scope.get('wgs', []):
        raise Refused('E-3 WG가 설치 scope 밖이다')
    prefix = f'data/corpus/tsg/RAN/email/{wg}/'
    sources = {name: sha for name, sha in state.get('artifacts', {}).items() if name.startswith(prefix)}
    if not any(name.startswith(prefix + 'source/') for name in sources) or any(
            prefix + name not in sources for name in ('threads.jsonl', 'manifest.json')):
        raise Refused('E-3 원문·정규 메일·manifest SHA가 없다')
    current = {relative_file(ROOT, path) for path in (ROOT / prefix).rglob('*') if path.is_file()}
    if current != sources.keys():
        raise Refused('E-3 원문·정규 메일 파일 목록이 설치 checkpoint와 다르다')
    for name in sources:
        recorded(state, ROOT / name)
    import run_bootstrap
    resources = run_bootstrap.resource_checkpoint()
    if resources != state.get('resources'):
        raise Refused('E-3 측정 직전 DB·컬렉션 신원이 설치 checkpoint와 다르다')
    db = resources.get('neo4j', {}).get(wg, {})
    if not db.get('id') or not db.get('created') or resources.get('qdrant') is None:
        raise Refused('E-3 읽기 전용 DB·컬렉션 신원을 얻지 못했다')
    configs = state.get('context', {}).get('email_cq_config', {})
    if any(configs.get(path.as_posix()) != file_hash(ROOT / path) for path in (CONFIG, CONFIG_E2)):
        raise Refused('E-1/E-2 CQ 설정이 설치 시작 신원과 다르다')
    identity = {'build_id': state['started'], 'context_sha256': digest(state['context']),
                'scope_sha256': file_hash(scope_path), 'sources': dict(sorted(sources.items())),
                'containers': resources['containers'], 'volumes': resources['volumes'],
                'neo4j': {'id': db['id'], 'created': db['created']},
                'cq_config_sha256': file_hash(ROOT / CONFIG), 'e2_cq_config_sha256': file_hash(ROOT / CONFIG_E2)}
    return identity, state, resources


def stable_context(wg, identity, state, resources):
    """원문·설정·scope·상태·DB가 측정 중 변경되었으면 결과 저장을 거부한다."""
    after_identity, after_state, after_resources = context(wg)
    if (identity, state, resources) != (after_identity, after_state, after_resources):
        raise Refused('E-3 측정 도중 원문·설정·설치 상태 또는 DB 신원이 바뀌었다')


def input_counts(wg):
    corpus = ROOT / 'data/corpus/tsg/RAN/email' / wg
    manifest = read(corpus / 'manifest.json')
    recorded_counts = manifest.get('counts') if isinstance(manifest, dict) else None
    if not isinstance(recorded_counts, dict) or any(
            type(recorded_counts.get(key)) is not int or recorded_counts[key] < 0
            for key in ('threads', 'messages_out')):
        raise Refused('E-1 manifest 계수는 음수가 아닌 정수여야 한다')
    keys, messages = set(), 0
    with (corpus / 'threads.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            rec = json.loads(line)
            if not isinstance(rec, dict):
                raise Refused('E-1 정규 메일의 각 행은 JSON 객체여야 한다')
            key = rec.get('thread_key')
            rows = rec.get('messages')
            if (not isinstance(key, str) or not key.strip() or key in keys or rec.get('wg') != wg or
                    not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows)):
                raise Refused('E-1 정규 메일의 WG·thread key·messages 계약이 다르다')
            keys.add(key)
            messages += len(rows)
    if not keys:
        raise Refused('E-1 최초 입력 계약에는 정규 메일이 필요하다')
    counts = {'threads': len(keys), 'messages_out': messages}
    if any(recorded_counts[k] != v for k, v in counts.items()):
        raise Refused('E-1 manifest 계수와 정규 메일 전수 계수가 다르다')
    return counts


def dataset(wg, counts):
    config = read(ROOT / CONFIG)
    expected_ids = [f'E-CQ1-{n}' for n in range(1, 8)] + [f'E-CQ2-{n}' for n in range(1, 6)] + [f'E-CQ3-{n}' for n in range(1, 7)]
    if config.get('kind') != 'authored_email_e1_cq_templates' or [q.get('id') for q in config.get('questions', [])] != expected_ids:
        raise Refused('E-1 CQ 정의는 기존 순서의 18개 질문이어야 한다')
    questions = []
    for original in config['questions']:
        question = dict(original)
        if question.pop('blocking', None) is not True:
            raise Refused('E-1 CQ는 모두 blocking이어야 한다')
        for key, value in counts.items():
            for field in ('question', 'cypher'):
                question[field] = question[field].replace('{' + key + '}', str(value))
        questions.append(question)
    return {'metadata': {'version': 'fresh-1', 'wg': wg, 'source': CONFIG.as_posix(),
                         'source_sha256': file_hash(ROOT / CONFIG), 'input_counts': counts,
                         'gate': '18/18 self-judging boolean pass'}, 'questions': questions}


def e2_dataset(wg):
    config = read(ROOT / CONFIG_E2)
    questions = config.get('questions', [])
    if config.get('kind') != 'authored_email_e2_cq_metadata' or [q.get('id') for q in questions] != [f'CQ{n}' for n in range(1, 9)] or any(
            q.get('blocking') is not (n < 8) or not q.get('question') or not q.get('category') for n, q in enumerate(questions, 1)):
        raise Refused('E-2 CQ는 기존 7개 blocking 및 CQ8 기록형을 보존해야 한다')
    return {'metadata': {'version': 'fresh-1', 'wg': wg, 'source': CONFIG_E2.as_posix(),
                         'source_sha256': file_hash(ROOT / CONFIG_E2)}, 'questions': questions}


def prepare(wg):
    ident, state, resources = context(wg)
    completed(state, f'email.p0.verify_normalization@{wg}')
    if any(key.startswith('email.p1.') and rec.get('status') for key, rec in state.get('steps', {}).items() if key.endswith('@' + wg)):
        raise Refused('E-1 CQ 입력 계약은 최초 적재 전에만 생성한다')
    counts = input_counts(wg)
    value = dataset(wg, counts)
    e2 = e2_dataset(wg)
    stable_context(wg, ident, state, resources)
    immutable(ROOT / 'logs/tsg/RAN/email' / wg / 'phase-1/cq_test_dataset.json', value)
    immutable(ROOT / 'logs/tsg/RAN/email' / wg / 'phase-2/cq_test_dataset.json', e2)
    immutable(directory(wg) / 'e1-input.json', {'identity': ident, 'counts': counts, 'dataset_sha256': digest(value),
              'e2_dataset_sha256': digest(e2)})


def e1_identity(wg, ident, state):
    result = dict(ident)
    result['e1_steps'] = {key: completed(state, key) for key in (
        f'email.p1.load@{wg}', f'email.p1.cq@{wg}')}
    input_path = directory(wg) / 'e1-input.json'
    recorded(state, input_path)
    prepared = read(input_path)
    if prepared['identity'] != ident:
        raise Refused('E-1 입력 계약과 현재 원문·DB·구축 신원이 다르다')
    dataset_path = ROOT / 'logs/tsg/RAN/email' / wg / 'phase-1/cq_test_dataset.json'
    recorded(state, dataset_path)
    if file_hash(dataset_path) != prepared['dataset_sha256']:
        raise Refused('E-1 CQ 정의가 최초 준비와 다르다')
    e2_path = ROOT / 'logs/tsg/RAN/email' / wg / 'phase-2/cq_test_dataset.json'
    recorded(state, e2_path)
    if file_hash(e2_path) != prepared['e2_dataset_sha256']:
        raise Refused('E-2 CQ 정의가 최초 준비와 다르다')
    cq = ROOT / 'logs/tsg/RAN/email' / wg / 'phase-1/cq_cypher_results.json'
    result['e1_cq_sha256'] = recorded(state, cq)
    verdict = read(cq)
    definitions = read(dataset_path)['questions']
    if verdict.get('metadata', {}).get('gate_100pct') is not True or len(verdict.get('results', [])) != 18 or any(
            item.get('status') != 'PASS' for item in verdict['results']):
        raise Refused('E-1의 18개 CQ 모두 PASS인 실제 검증 결과가 필요하다')
    if any(row.get('id') != definition['id'] or row.get('query') != definition['cypher'] or
           row.get('row', {}).get('pass') is not True for row, definition in zip(verdict['results'], definitions)):
        raise Refused('E-1 PASS 결과의 문항·실행 쿼리·boolean 판정이 최초 CQ와 다르다')
    return result


def measure_easy(wg):
    from neo4j import GraphDatabase, READ_ACCESS
    sys.path.insert(0, str(ROOT / 'scripts/common'))
    from common import axis, credentials
    driver = GraphDatabase.driver(axis.bolt_uri(wg), auth=credentials.neo4j_auth())
    try:
        with driver.session(default_access_mode=READ_ACCESS) as session:
            return session.run('MATCH ()-[r:ANCHORS]->() WHERE r.channel IS NULL RETURN count(r) AS n').single()['n']
    finally:
        driver.close()


def baseline(wg):
    source_identity, state, resources = context(wg)
    ident = e1_identity(wg, source_identity, state)
    if any(key.startswith(('email.p2.', 'email.p3.', 'email.p4.')) and key.endswith('@' + wg) and rec.get('status')
           for key, rec in state.get('steps', {}).items()):
        raise Refused('E-1 최초 보존량을 후속 메일 단계 뒤에 재설정할 수 없다')
    count = measure_easy(wg)
    if type(count) is not int or count < 0:
        raise Refused('E-1 실제 easy 보존량의 형식이 다르다')
    if measure_easy(wg) != count:
        raise Refused('E-1 보존량이 연속 측정 중 바뀌었다')
    stable_context(wg, source_identity, state, resources)
    if e1_identity(wg, source_identity, state) != ident:
        raise Refused('E-1 CQ 증거가 보존량 측정 도중 바뀌었다')
    immutable(directory(wg) / 'baseline.json', {'schema': 1, 'identity': ident, 'resources': resources,
              'easy_total_channel_null': count, 'query': 'MATCH ()-[r:ANCHORS]->() WHERE r.channel IS NULL RETURN count(r) AS n'})


def checked_baseline(wg, ident, state):
    key = f'email.p1.baseline@{wg}'
    completed(state, key)
    path = directory(wg) / 'baseline.json'
    recorded(state, path)
    value = read(path)
    if value.get('schema') != 1 or value.get('identity') != e1_identity(wg, ident, state) or type(value.get('easy_total_channel_null')) is not int or value['easy_total_channel_null'] < 0:
        raise Refused('E-3 최초 easy 기준의 원문·DB·scope·구축 신원이 다르다')
    return value


def coverage_identity(wg, ident, state, resources):
    baseline_value = checked_baseline(wg, ident, state)
    steps = {f'email.p3.{name}@{wg}': completed(state, f'email.p3.{name}@{wg}') for name in E3_PRODUCERS}
    prefix = f'logs/tsg/RAN/email/{wg}/phase-3/'
    # CQ 자신의 결과 파일은 선행 입력이 아니다. 실패 후 재시도에서도 같은 계약을 소비한다.
    outputs = {prefix + name: recorded(state, ROOT / prefix / name) for name in E3_INPUTS}
    value = {'identity': ident, 'baseline_sha256': digest(baseline_value), 'e3_steps': steps,
             'resources': resources, 'e3_outputs': dict(sorted(outputs.items()))}
    return value, baseline_value


def measurement_module(wg):
    path = ROOT / 'scripts/tsg/RAN/email' / wg / 'phase-3/validation/01_validate_hard_anchor_cq.py'
    spec = importlib.util.spec_from_file_location('email_e3_measurement_' + wg, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def measure_coverage(wg):
    module = measurement_module(wg)
    from neo4j import READ_ACCESS
    with closing(module.QdrantClient(host='localhost', port=6333, timeout=120)) as qc, \
            closing(module.GraphDatabase.driver(module.s3.NEO4J_URI, auth=module.s3.NEO4J_AUTH)) as driver:
        class ReadOnlyDriver:
            def session(self, **kwargs):
                kwargs["default_access_mode"] = READ_ACCESS
                return driver.session(**kwargs)
        # 기존 CQ-3-10의 KG∩VDB distinct pair 함수를 그대로 사용한다.
        return module.measure_section_coverage(qc, ReadOnlyDriver())


def markdown(wg, coverage):
    return (f'# {wg} E-3 새 설치 실측\n\n'
            f'Section KG∩VDB 커버리지: {coverage["frac"]} ({coverage["pct_str"]}%).\n'
            f'미임베딩 gap: {coverage["gap"]}쌍.\n\n'
            'known limitation: 미임베딩 Section 쌍은 해당 TS VDB의 의미 앵커 검색 대상에 포함되지 않는다.\n'
            '측정 근거와 원문·scope·DB·최초 E-1 기준의 SHA는 coverage.json에 기록하며, 기존 내용과 다르면 저장을 거부한다.\n').encode()


def seal_coverage(wg):
    ident, state, resources = context(wg)
    evidence, _ = coverage_identity(wg, ident, state, resources)
    cov = measure_coverage(wg)
    if any(type(cov.get(k)) is not int or cov[k] < 0 for k in ('embedded', 'kg_pairs', 'gap')) or cov['embedded'] + cov['gap'] != cov['kg_pairs']:
        raise Refused('E-3 커버리지 분자·분모·gap 보존이 다르다')
    expected_pct = round(100.0 * cov['embedded'] / cov['kg_pairs'], 1) if cov['kg_pairs'] else 0.0
    if cov.get('frac') != f'{cov["embedded"]}/{cov["kg_pairs"]}' or cov.get('pct') != expected_pct or cov.get('pct_str') != f'{expected_pct:.1f}':
        raise Refused('E-3 커버리지 표시값과 실제 측정이 다르다')
    if measure_coverage(wg) != cov:
        raise Refused('E-3 커버리지가 연속 측정 중 바뀌었다')
    stable_context(wg, ident, state, resources)
    if coverage_identity(wg, ident, state, resources)[0] != evidence:
        raise Refused('E-3 선행 증거가 커버리지 측정 도중 바뀌었다')
    content = markdown(wg, cov)
    immutable(directory(wg) / 'coverage.json', {'schema': 1, 'evidence': evidence, 'coverage': cov,
              'markdown_sha256': hashlib.sha256(content).hexdigest()})
    immutable_bytes(directory(wg) / 'step3_measured_results.md', content)


def probe_output(wg):
    """기존 전량 MATCH/scroll probe를 실행해 JSON만 받는다. 원문 측정 코드 재작성 없음."""
    script = ROOT / 'scripts/tsg/RAN/email' / wg / 'phase-3/verification/cr_channel_s1_probe.py'
    result = subprocess.run([sys.executable, str(script)], cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode:
        raise Refused(f'E-3 CR 전량 probe가 종료 코드 {result.returncode}로 실패했다')
    try:
        value = json.loads(result.stdout)
    except ValueError as exc:
        raise Refused('E-3 CR probe가 단일 JSON 측정 결과를 반환하지 않았다') from exc
    if not isinstance(value, dict) or not isinstance(value.get('cr_agree_tdoc'), dict):
        raise Refused('E-3 CR probe 측정 결과와 동의율은 JSON 객체여야 한다')
    basis = value.get('cr_agree_tdoc', {})
    agree, total = basis.get('agree'), basis.get('total')
    if type(agree) is not int or type(total) is not int or not 0 < agree < total or not 0.0 < round(agree / total, 6) < 1.0:
        raise Refused('E-3 CR 동의율은 기존 consumer의 0<agree/total<1 조건을 충족해야 한다')
    required = ('cr_total', 'cr_tdocNumber_null', 'cr_tdocNumber_distinct',
                'semantic_tdoc_edges', 'chunks_scanned', 'chunks_citing_cr',
                'pairs_chunk_cr', 'pairs_message_cr', 'distinct_crs_cited',
                'merge_key_collisions_with_semantic_tdoc')
    if any(type(value.get(key)) is not int or value[key] < 0 for key in required):
        raise Refused('E-3 CR 전량 probe의 측정 필드가 부족하거나 음수다')
    if not total <= value['chunks_citing_cr'] <= value['chunks_scanned']:
        raise Refused('E-3 CR 동의율 분모와 실제 청크 계수가 다르다')
    return value, file_hash(script)


def seal_cr_probe(wg):
    ident, state, resources = context(wg)
    first_baseline = checked_baseline(wg, ident, state)
    prior = {f'email.p3.{name}@{wg}': completed(state, f'email.p3.{name}@{wg}')
             for name in ('hard_anchors', 'theta_prune', 'deterministic')}
    prefix = f'logs/tsg/RAN/email/{wg}/phase-3/'
    inputs = {prefix + name: recorded(state, ROOT / prefix / name) for name in (
        's3_semantic_channel_stats.json', 's4_theta_derivation.json', 's4_deterministic_channel_stats.json')}
    if state.get('steps', {}).get(f'email.p3.cr_anchors@{wg}', {}).get('status'):
        raise Refused('E-3 CR 앵커 생성 뒤에 최초 동의율을 재설정할 수 없다')
    value, script_sha = probe_output(wg)
    if probe_output(wg) != (value, script_sha):
        raise Refused('E-3 CR probe 전량 결과가 연속 측정 중 바뀌었다')
    stable_context(wg, ident, state, resources)
    if checked_baseline(wg, ident, state) != first_baseline or any(
            recorded(state, ROOT / name) != checksum for name, checksum in inputs.items()):
        raise Refused('E-3 CR probe의 선행 증거가 측정 중 바뀌었다')
    value['_fresh_evidence'] = {'identity': ident, 'resources': resources, 'prior_steps': prior,
                                'prior_outputs': inputs, 'producer_sha256': script_sha, 'measurements': 2}
    immutable(ROOT / 'logs/tsg/RAN/email' / wg / 'phase-3/verification/cr_channel_s1_probe.json', value)


def consume(wg):
    ident, state, resources = context(wg)
    evidence, value = coverage_identity(wg, ident, state, resources)
    completed(state, f'email.p3.coverage@{wg}')
    path = directory(wg) / 'coverage.json'
    recorded(state, path)
    coverage = read(path)
    doc = directory(wg) / 'step3_measured_results.md'
    recorded(state, doc)
    if coverage.get('schema') != 1 or coverage.get('evidence') != evidence or file_hash(doc) != coverage.get('markdown_sha256') or doc.read_bytes() != markdown(wg, coverage['coverage']):
        raise Refused('E-3 실측 커버리지 계약의 신원·문서 SHA가 다르다')
    return value['easy_total_channel_null'], doc
