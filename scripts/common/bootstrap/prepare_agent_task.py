#!/usr/bin/env python3
"""prepare_agent_task.py — 승인 에이전트가 사용할 재현 가능한 작업팩을 만든다.

Spec: docs/common/process/internal_agent_guide.md.
Ontology: 기존 검색·근거 기록·검증 계약을 그대로 사용한다.
Cycle: 사내 배포 준비 / 에이전트 중립 진입점.
배경: 임베딩과 검색은 로컬, 답변·기획 판단은 사내 승인 에이전트가 수행한다.
사용: --kind answer|feature-planning|report|answer-maintenance|condition-recovery
      --input FILE --case-id ID --output NEW_DIRECTORY.
LLM 호출: 기본 0건. --run은 사용자가 지정한 승인 CLI에 task.md를 표준입력으로 전달한다.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from approved_cli_runner import invoke

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
COMMON_GUIDE = 'docs/common/process/internal_agent_guide.md'
REFERENCES = {
    'answer': [
        'scripts/capability/answer/answer_pipeline/system_prompt.md',
        '.claude/skills/spectra-answer/SKILL.md',
        'scripts/capability/answer/README.md',
        'docs/capability/answer/standards/english_canonical_retrieval.md',
    ],
    'feature-planning': [
        'scripts/capability/feature-planning/README.md',
        'docs/capability/feature-planning/steps/process.md',
        'scripts/capability/feature-planning/run_case.py',
        'scripts/capability/feature-planning/audit_feature_plan.py',
    ],
    'report': [
        'docs/capability/answer/reports/report_catalog.md',
        'docs/capability/answer/reports/meeting_report_guide.md',
        'scripts/capability/answer/reports/generate_meeting_report.py',
        'scripts/capability/answer/reports/approved_report_agent.py',
        'scripts/capability/answer/reports/validate_block_report.py',
    ],
}
EVIDENCE_KINDS = {'answer-maintenance': 'maintain', 'condition-recovery': 'recover'}
for _kind, _module in (('answer-maintenance', 'answer_maintenance'),
                       ('condition-recovery', 'condition_recovery')):
    REFERENCES[_kind] = [*REFERENCES['answer'],
                         f'scripts/common/common/{_module}.py',
                         'scripts/common/bootstrap/run_evidence_workflow.py',
                         'scripts/capability/answer/answer_pipeline/board_write_retrieval_log.py']


def validate_evidence_input(kind: str, raw: bytes) -> dict:
    """Check the exact JSON and engine contract before creating a task pack."""
    common = str(ROOT / 'scripts/common')
    if common not in sys.path:
        sys.path.insert(0, common)
    from common.evidence_workflow import engine_for, strict_json
    value = strict_json(raw)
    engine_for(EVIDENCE_KINDS[kind]).validate_request(value)
    return value


def runner_argv(config_path: Path) -> list[str]:
    config = json.loads(config_path.read_text(encoding='utf-8'))
    argv = config.get('argv') if isinstance(config, dict) else None
    if not isinstance(argv, list) or not argv or any(not isinstance(x, str) or not x or '\x00' in x for x in argv):
        raise ValueError('runner 설정은 비어 있지 않은 문자열 배열 {"argv": [...]} 형식이어야 합니다')
    return argv


def validate_task_runner(argv: list[str]) -> None:
    """작업 전체를 실행하는 내장 adapter는 task 모드를 명시해야 한다."""
    adapter = 0
    if re.fullmatch(r'python(?:\d+(?:\.\d+)*)?', Path(argv[0]).name):
        adapter = next((index for index, value in enumerate(argv[1:], 1)
                        if not value.startswith('-')), 0)
    if Path(argv[adapter]).name != 'approved_cli_runner.py':
        return  # 조직별 runner의 인자·응답 계약은 해당 CLI가 관리한다.
    parser = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    parser.add_argument('--mode', action='append', choices=('json', 'task'))
    try:
        modes = parser.parse_known_args(argv[adapter + 1:])[0].mode
    except argparse.ArgumentError as exc:
        raise ValueError('--run의 내장 runner에는 --mode task를 한 번 지정합니다') from exc
    # 실제 adapter와 같은 argparse 약어/등호 표기도 파싱해 중복의 마지막 값 우회를 막는다.
    if modes != ['task']:
        raise ValueError('--run의 내장 runner에는 --mode task를 한 번 지정합니다')


def execution_python(root: Path = ROOT) -> str:
    """venv symlink를 resolve하지 않고 작업팩을 만든 해석기를 고정한다."""
    executable = Path(sys.executable).absolute()
    try:
        return executable.relative_to(root.absolute()).as_posix()
    except ValueError:
        return str(executable)


def runner_env() -> dict[str, str]:
    """승인 CLI의 Python 자식도 작업팩 생성과 같은 설치 환경을 사용한다."""
    env = dict(os.environ)
    env['PATH'] = str(Path(sys.executable).absolute().parent) + os.pathsep + env.get('PATH', '')
    if sys.prefix != sys.base_prefix:
        env['VIRTUAL_ENV'] = sys.prefix
    return env


def prepare(kind: str, input_path: Path, case_id: str, output: Path, root: Path = ROOT) -> Path:
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', case_id):
        raise ValueError('case-id는 영문·숫자로 시작하는 영문·숫자·밑줄·하이픈 1~80자로 지정합니다')
    if kind not in REFERENCES:
        raise ValueError(f'지원하는 작업: {", ".join(REFERENCES)}')
    raw = input_path.read_bytes()
    question = raw.decode('utf-8')
    if not question.strip():
        raise ValueError('입력 파일에 질문 또는 feature 요구사항을 작성합니다')
    evidence_mode = EVIDENCE_KINDS.get(kind)
    if evidence_mode:
        validate_evidence_input(kind, raw)
    input_name = 'input.json' if evidence_mode else 'input.md'
    references = [COMMON_GUIDE, *REFERENCES[kind]]
    missing = [x for x in references if not (root / x).is_file()]
    if missing:
        raise ValueError(f'작업 규칙 파일이 없습니다: {missing}')
    output = output.resolve()
    if output.exists():
        raise ValueError('output은 아직 존재하지 않는 새 디렉토리로 지정합니다')
    try:
        relative_output = output.relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError('output은 이 저장소 내부의 새 디렉토리로 지정합니다') from exc
    if not output.is_relative_to(root.resolve() / 'logs'):
        raise ValueError('작업팩 output은 소스 선별에서 제외되는 저장소 logs 내부에 지정합니다')
    if any(c in relative_output for c in ('\n', '\r', '`')):
        raise ValueError('output 경로에 개행 또는 backtick을 사용할 수 없습니다')
    case_roots = ('docs/capability/answer/cases', 'docs/capability/feature-planning/cases',
                  'logs/capability/answer/reports')
    if any(output.is_relative_to(root.resolve() / reserved) for reserved in case_roots):
        raise ValueError('작업팩 output은 최종 케이스·보고서 트리 밖의 새 디렉토리로 지정합니다')
    case = (f'logs/capability/answer/reports/{case_id}' if kind == 'report'
            else f'docs/capability/{"answer" if evidence_mode else kind}/cases/{case_id}')
    if (root / case).exists():
        raise ValueError('같은 ID의 케이스가 이미 있습니다. 새 ID를 사용하거나 기존 재생성 절차를 따릅니다')
    if kind == 'feature-planning' and (root / 'logs/capability/feature-planning' / case_id).exists():
        raise ValueError('같은 ID의 feature 회수 로그가 이미 있습니다. 새 ID를 사용합니다')
    interpreter = execution_python(root)
    prior_answer_rule = ('입력 JSON에 명시한 기존 답변만 유지보수·후속 검토 입력으로 읽고, 다른 개인 케이스의 답변은 복사하지 마세요.'
                         if evidence_mode else '기존 개인 케이스의 답변을 복사하지 마세요.')
    instructions = f'''이 저장소의 SPECTRA {kind} 작업을 수행하세요.

저장소 루트에서 작업하고 아래 규칙 파일을 먼저 읽으세요. {prior_answer_rule}
회사에서 승인한 에이전트 인증을 사용하세요. 임베딩은 embedding_registry.py의 등록된 로컬 모델을 사용하며 기본은 고정 BAAI/bge-m3입니다. 실제 검색 대상 컬렉션의 모델·판본과 해당 프로필의 문서·질의 처리 규칙을 확인하세요.
자격증명 원문을 출력·작업팩·원장에 옮기지 마세요. 서비스 조회가 실패하면 실제 오류를 보고하세요.
새 데이터 구축이나 DB 변경은 이 답변·기획 작업에 포함되지 않습니다.

작업 ID: {case_id}
입력 원본: {relative_output}/{input_name}
최종 케이스 디렉토리: {case}
최종 케이스는 새 ID의 새 디렉토리에서 만들고 기존 케이스와 해시가 기록된 결과를 보존하세요.
Python 명령: {shlex.quote(interpreter)}
모든 Python 도구는 위 해석기로 실행하세요. 작업팩을 만든 가상환경의 의존성과 로컬 모델 계약을 사용합니다.

읽을 규칙:
''' + '\n'.join(f'- {x}' for x in references) + '\n\n'
    if kind == 'answer':
        instructions += '''질문 언어로 답변하되 검색어는 영어 기준으로 구성하세요. spectra-answer 절차의
ToC sweep, 의미검색 probe, 전체 chunk 회수, cross-WG/KG 확인, 외부 원문 교차 확인을 수행하세요.
승인 에이전트가 제공하는 웹 검색·문서 읽기 도구로 외부 확인을 수행하고 실제 조회 기록을 남기세요.
board_write_retrieval_log.py로 retrieval_log.json과 본문 sidecar를 생성하세요.
근거가 확보된 뒤 01_spectra_answer.md와 01_spectra_answer_audit_trail.md를 작성하세요.
audit_answer.py의 --help와 규칙서의 현재 CLI를 확인해 검사하고 독립 검토 후 --seal-answer를 수행하세요.
게이트의 실패를 우회하거나 측정하지 않은 완료를 기록하지 마세요.
'''
    elif kind == 'feature-planning':
        command = shlex.join([interpreter, 'scripts/capability/feature-planning/run_case.py', '--feature', 'FEATURE_KEYWORD', '--case-id', case_id, '--case-dir', case])
        instructions += f'''입력 요구사항에서 feature 키워드와 추가 anchor를 정하고 FEATURE_KEYWORD를 바꿔 다음 도구를 사용하세요.
{command}
도구의 Step 0~6 근거 산출물을 읽고 Step 4 웹 공백은 실제 원문으로 보강하세요.
PENDING 판단 자리는 승인 에이전트가 근거에 따라 작성합니다. synthesize.py의 현재 규칙과
promote_case.py의 변경 계약을 먼저 확인하고 본문 해시가 기록된 기존 케이스를 직접 수정하지 마세요.
판단을 수정할 때는 synthesis.json 수정 → synthesize.py 재렌더링 → 실제 원문 대조·필요 검사·
독립 검토 순서로 진행하세요. 렌더링한 본문을 직접 고쳐 합성 입력과 다르게 만들지 마세요.
위 검토를 마친 뒤 run_case.py의 --close로 본문 해시를 기록하세요.
이어서 build_feature_ui.py --case-dir <케이스 경로>로 UI와 전체 색인을 만들고,
audit_feature_plan.py --case-dir <케이스 경로>로 최종 감사를 실행해 통과 근거를 남기세요.
기존 전체 색인을 보존할 때만 build_feature_ui.py에 --no-index를 추가하세요.
선택적으로 조건 후속 검토를 사용할 때는 run_evidence_workflow.py --mode recover의 입력 계약과
실행 기록을 확인하세요. 재렌더링한 01_feature_plan.md 전체가 해당 workflow의 candidate.md와
정확히 일치하고 독립 검토를 통과할 때 synthesize.py --close --evidence-workflow <실행 폴더>로
본문 해시와 후속 검토의 실행 기록을 함께 저장합니다. 내용이 바뀌었다면 새 실행에서 다시
검토한 뒤 그 기록을 사용하세요. 기획 초안 생성과 최종 기획 완료를 구분하세요.
'''
    elif evidence_mode:
        workflow = f'{relative_output}/workflow'
        command = shlex.join([interpreter, '-B', 'scripts/common/bootstrap/run_evidence_workflow.py',
                              '--mode', evidence_mode, '--input', f'{relative_output}/{input_name}',
                              '--output', workflow])
        resume = shlex.join([interpreter, '-B', 'scripts/common/bootstrap/run_evidence_workflow.py',
                             '--mode', evidence_mode, '--input', f'{relative_output}/{input_name}',
                             '--output', workflow, '--resume', '--response', 'SESSION_RESPONSE_JSON'])
        seal = shlex.join([interpreter, '-B',
                           'scripts/capability/answer/answer_pipeline/board_write_retrieval_log.py',
                           '--log', f'{case}/retrieval_log.json', '--answer', f'{case}/01_spectra_answer.md',
                           '--seal-answer', '--evidence-workflow', workflow])
        instructions += f'''이 작업은 저장된 답변을 명시적으로 읽는 판본 유지보수 또는 조건 후속 검토입니다.
독립적인 최초 답변 생성과 구분하고 입력의 기존 답변을 해당 검토에만 사용하세요.
입력 JSON의 질문·범위·판본을 유지하고 원문을 임의로 줄이지 마세요. 실제 로컬 검색·KG 조회·
전체 본문 회수 기록으로 source unit의 출처·판본·위치·완전성을 확인하세요. 입력에 기록한
최초 제공 ID와 원문 projection도 실제 입력 기록에 대조하세요. 해시만으로 원문의 진위나
완전성을 판정하지 마세요. 입력 계약은 위 모듈의 validate_request와 stage 계약을 따릅니다.

현재 대화에서 다음 명령을 실행하세요. 별도 에이전트 CLI 설정은 필요하지 않습니다.
{command}

awaiting_session_result(종료 코드 4)이면 출력된 단계의 task.json과 입력을 읽고 판단을 진행하세요.
기존 답변을 보지 않는 기준 작성과 독립적인 새 답변 작성은 해당 task의 payload만 받은 새 문맥의
에이전트·대화에 맡기세요. 새 문맥을 준비할 수 없으면 대기를 유지하고 독립 판단으로 기록하지 마세요.
response_template의 식별정보를 유지하고 실제 agent·execution_id와 판단 result를 새 응답 파일에 작성하세요.
SESSION_RESPONSE_JSON을 그 파일 경로로 바꿔 같은 workflow를 이어갑니다.
{resume}
다음 단계가 준비되면 같은 절차를 반복하세요. 수용한 응답은 보존하며, 요청·원문·코드가 바뀌면 새 workflow에서 시작하세요.
선택한 자동 위임은 최초 명령에 --runner-config와 승인 JSON runner의 파일 경로를 지정합니다.
내장 예시는 scripts/common/bootstrap/config/approved_agent_codex_json.json과 approved_agent_claude_json.json입니다.
작업팩 전체의 task runner와 단계별 JSON runner를 구분하고 회사의 인증·연결 설정을 유지하세요.

workflow 폴더의 request.json·receipt.json·calls와 완료 후 result.json·candidate.md를 읽으세요.
새 개정은 새 logs 하위 폴더를 사용하고 현재 개정의 단계 대기는 위 --resume으로 이어갑니다.
응답 수용·명령 exit 0은 해당 단계의 처리 상태입니다. review_required·Uncertain·무효 응답과
원문 projection 공백을 먼저 해결하세요. ready_for_independent_review는 후속 독립 검토의
후보 상태이며 최종 업무 완료와 구분합니다. 모든 판단은 단계별 입력·출력 계약과 검증을 거쳐야 합니다.

후보와 실제 검색 근거를 새 답변 케이스에 연결하세요. candidate.md와 본문 바이트가 일치하도록
01_spectra_answer.md를 보존하고 작업 모드를 감사 기록에 표시하세요. 질문 언어·출처·판본과
주장별 근거를 01_spectra_answer_audit_trail.md에 대조하고 board_write_retrieval_log.py로
실제 probe·전체 본문 sidecar·KG·외부 원문 확인 기록을 갖춘 retrieval_log.json을 만드세요.
기존 답변의 검색 기록을 새 판본의 검색 기록으로 바꿔 적지 마세요. spectra-answer의 기존
인용·본문·원장 감사와 새 독립 검토를 통과한 뒤에만 아래 명령으로 본문 해시와 실행 근거를 함께 기록하세요.
{seal}
해시 기록 후 audit_answer.py --answer <본문> --strict와 감사 trail 검사를 다시 실행하세요.
최종 본문을 바꾸어야 하면 새 입력·새 workflow 경로에서 검토하고 현재 후보를 덮어쓰지 마세요.
'''
    else:
        instructions += f'''요구사항에서 회의·기술·기간·독자를 확인하고 report_catalog에서 해당 보고서 도구를 선택하세요.
도구의 현재 --help와 가이드를 읽고 실제 로컬 DB의 범위와 데이터 존재를 확인하세요.
approved_report_agent.py의 현재 대화 작업·응답 계약을 읽으세요.
SPECTRA_REPORT_AGENT_MODE=session과 SPECTRA_REPORT_AGENT_LOG_DIR={case}/agent-calls를 지정하세요.
완성 보고서는 --no-llm 없이 선택한 생성기를 실행하고 --output-dir {case}를 사용하세요.
판단 입력이 준비되어 종료 코드 4로 대기하면 출력된 request.json·prompt.txt를 현재 대화에서 읽으세요.
해당 요청의 응답 양식에 실제 에이전트 식별정보와 판단 text를 채워 response.json을 작성하고 같은 생성기 명령을 재실행하세요.
다음 판단이 준비되면 반복합니다. 회사 포지션 JSON과 최종 서술은 원래 JSON 검증·수치 계산·렌더링에 연결됩니다.
별도 CLI 자동 위임을 선택한 경우에만 SPECTRA_REPORT_AGENT_MODE=cli와 SPECTRA_AGENT_RUNNER_CONFIG를 지정하세요.
내장 JSON runner 예시는 scripts/common/bootstrap/config/approved_agent_codex_json.json과 approved_agent_claude_json.json입니다.
작업팩 전체의 task runner와 내부 판단의 JSON runner를 구분하고 회사의 인증·설정·규칙을 유지하세요.
반환된 포지션이 실제 빈 배열인지, 무효 응답인지 구분하세요. 깨진 JSON이나 호출 실패를 중립 판정으로 숨기지 마세요.
데이터만 확인할 때는 --no-llm으로 표·부록·초안을 만들 수 있습니다. 이 모드에서는 에이전트 판단과
그 판단에 의존하는 포지션·권고·최종 서술을 미완료로 표시하고, 완성 보고서 인수와 구분하세요.
각 해석을 조회한 원문과 연결하고 적용 가능한 전용 검증기(블록 보고서는 validate_block_report.py)를 실제 DB와 실행하세요.
새 독립 검토자가 수치·인용·원문·결론을 대조하게 하고, 지적을 해결한 뒤 최종 산출물 SHA와 감사 근거를 보존하세요.
전용 감사가 없는 보고서의 검토 범위를 기록하세요. 미측정 신뢰도·자동 완성·실행 시간을 만들어 쓰지 마세요.
호출 기록의 returned 값이나 생성기의 exit 0만으로 최종 보고서의 품질·완료를 판정하지 마세요.
'''
    if evidence_mode:
        instructions += f'\n구조화 입력 전체는 {relative_output}/{input_name}에서 읽으세요.\n'
    else:
        instructions += '\n입력 내용:\n\n' + question.rstrip() + '\n'
    manifest = {
        'schema': 1, 'kind': kind, 'case_id': case_id, 'input_sha256': hashlib.sha256(raw).hexdigest(),
        'python_executable': interpreter,
        'case_dir': case, 'input_file': input_name, 'status': 'prepared', 'references': [
            {'path': x, 'sha256': hashlib.sha256((root / x).read_bytes()).hexdigest()} for x in references
        ],
    }
    if evidence_mode:
        manifest.update(workflow_mode=evidence_mode, workflow_dir=workflow)
    output.mkdir(parents=True)
    (output / input_name).write_bytes(raw)
    (output / 'task.md').write_text(instructions, encoding='utf-8')
    (output / 'task.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return output / 'task.md'


def record_execution(folder: Path, state: str, *, exit_code: int | None = None) -> None:
    """Record CLI transport separately from artifact acceptance."""
    sys.path.insert(0, str(ROOT / 'scripts/common/common'))
    from atomic_io import write_json_atomic
    path = folder / 'task.json'
    value = json.loads(path.read_text(encoding='utf-8'))
    value['execution'] = {'state': state, 'exit_code': exit_code,
                          'recorded_at': datetime.now(timezone.utc).isoformat()}
    write_json_atomic(path, value)


def task_status(folder: Path, root: Path = ROOT) -> dict:
    """Read input integrity and CLI state; never infer approval from a returned call."""
    value = json.loads((folder / 'task.json').read_text(encoding='utf-8'))
    checks = []
    for base, relative, expected in [
            (folder, value['input_file'], value['input_sha256']),
            *((root, row['path'], row['sha256']) for row in value['references'])]:
        path = base / relative
        if Path(relative).is_absolute() or not path.resolve().is_relative_to(base.resolve()):
            raise ValueError('작업팩의 파일 경로가 허용 범위를 벗어납니다')
        matches = path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == expected
        checks.append({'path': relative, 'unchanged': matches})
    return {'kind': value['kind'], 'case_id': value['case_id'],
            'preparation': value['status'], 'execution': value.get('execution', {'state': 'not_run'}),
            'inputs_unchanged': all(row['unchanged'] for row in checks), 'checks': checks,
            'acceptance': 'requires_artifact_audit_and_independent_review'}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--kind', choices=REFERENCES)
    parser.add_argument('--input', type=Path)
    parser.add_argument('--case-id')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--status', type=Path, help='기존 작업팩의 입력·규칙 해시와 실행 전달 상태만 조회')
    parser.add_argument('--runner-config', type=Path, help='승인 CLI의 argv JSON; shell을 사용하지 않음')
    parser.add_argument('--run', action='store_true', help='준비한 작업을 승인 CLI의 표준입력에 전달')
    args = parser.parse_args(argv)
    if args.status:
        if any((args.kind, args.input, args.case_id, args.output, args.run, args.runner_config)):
            parser.error('--status는 작업 생성·실행 옵션과 함께 사용하지 않습니다')
        try:
            result = task_status(args.status)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result['inputs_unchanged'] else 1
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f'FAIL: {exc}', file=sys.stderr)
            return 2
    if not all((args.kind, args.input, args.case_id, args.output)):
        parser.error('작업 생성에는 --kind, --input, --case-id, --output이 필요합니다')
    if args.run and not args.runner_config:
        parser.error('--run에는 --runner-config가 필요합니다')
    try:
        command = runner_argv(args.runner_config) if args.runner_config else None
        if args.run:
            validate_task_runner(command)
        task = prepare(args.kind, args.input, args.case_id, args.output)
        print(f'PREPARED: {task.relative_to(ROOT)}')
        if args.run:
            # 인증은 승인 CLI가 관리한다. .env를 읽거나 shell로 명령을 해석하지 않는다.
            record_execution(task.parent, 'running')
            try:
                code = invoke(command, input=task.read_text(encoding='utf-8'), text=True,
                              capture_output=False, cwd=ROOT, env=runner_env()).returncode
            except Exception:
                record_execution(task.parent, 'failed')
                raise
            except BaseException:
                record_execution(task.parent, 'interrupted')
                raise
            record_execution(task.parent, 'returned' if code == 0 else 'failed', exit_code=code)
            return code
    except (OSError, ValueError, UnicodeError) as exc:
        print(f'FAIL: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
